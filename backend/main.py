"""
Neural Flow Baq - Motor de Simulación
Orquesta la simulación completa con cualquier controlador.
"""

import csv
import os
import time
import logging
import threading
from typing import Callable, Dict, List, Optional

import config
from sumo_interface import SumoInterface
from controllers.controllers import BaseController, get_controller, CONTROLLER_MAP
from ppo_manager import GestorPPO, RLController

logger = logging.getLogger(__name__)


class SimulationRunner:
    """
    Ejecuta una simulación completa con el controlador indicado.
    Emite eventos en tiempo real vía callback y/o socketio.
    """

    def __init__(self, socketio=None, gestor_ppo: Optional[GestorPPO] = None):
        self.socketio = socketio
        self.gestor_ppo = gestor_ppo
        self._running = False
        self._stop_requested = False
        self._thread: Optional[threading.Thread] = None
        self._current_algo: Optional[str] = None
        self._sumo: Optional[SumoInterface] = None
        self._metrics_buffer: List[Dict] = []

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def current_algorithm(self) -> Optional[str]:
        return self._current_algo

    def start(self, algorithm: str, flow_level: str = "normal",
              duration: int = None, on_step: Callable = None):
        """Inicia la simulación en un hilo separado."""
        if self._running:
            self.stop()
            time.sleep(1)

        self._stop_requested = False
        self._current_algo = algorithm
        self._metrics_buffer = []

        def run():
            self._running = True
            try:
                self._run_simulation(algorithm, flow_level, duration, on_step)
            except Exception as e:
                logger.error(f"Error en simulación: {e}", exc_info=True)
                if self.socketio:
                    self.socketio.emit("sim_error", {"error": str(e)})
            finally:
                self._running = False
                self._current_algo = None

        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()

    def stop(self):
        """Detiene la simulación."""
        self._stop_requested = True
        if self._sumo is not None:
            try:
                self._sumo.stop()
            except Exception:
                pass

    def _run_simulation(self, algorithm: str, flow_level: str, duration: int, on_step: Callable):
        """Lógica principal de la simulación."""
        multiplier = config.FLOW_MULTIPLIERS.get(flow_level, 1.0)
        max_steps = duration or config.SIM_DURATION

        label = f"{algorithm}_{int(time.time())}"
        self._sumo = SumoInterface(flow_multiplier=multiplier, label=label)

        logger.info(f"Iniciando simulación: {algorithm} | Tráfico: {flow_level} ({multiplier}x)")
        started = self._sumo.start()
        if not started:
            raise RuntimeError("No se pudo iniciar SUMO")

        if self.socketio:
            self.socketio.emit("sim_started", {
                "algorithm": algorithm,
                "flow_level": flow_level,
                "multiplier": multiplier,
                "max_steps": max_steps,
            })

        # Crear controlador
        if algorithm == "rl":
            if self.gestor_ppo is None:
                raise RuntimeError("GestorPPO no disponible para RL")
            controller = RLController(self._sumo, self.gestor_ppo)
        else:
            controller = get_controller(algorithm, self._sumo)

        # Estadísticas acumuladas
        total_wait_ns = 0.0
        total_wait_ew = 0.0
        total_throughput = 0
        step_count = 0

        # Exportación CSV
        csv_path = os.path.join(
            config.RESULTS_DIR,
            f"sim_{algorithm}_{flow_level}_{int(time.time())}.csv"
        )
        csv_file = open(csv_path, "w", newline="")
        csv_writer = csv.DictWriter(csv_file, fieldnames=[
            "step", "phase", "phase_duration",
            "queue_ns", "queue_ew", "wait_ns", "wait_ew",
            "throughput", "vehicle_count", "action"
        ])
        csv_writer.writeheader()

        try:
            while not self._sumo.is_done() and step_count < max_steps and not self._stop_requested:
                state = self._sumo.get_full_state()

                # Decidir acción
                if isinstance(controller, RLController):
                    action = controller.decide(state)
                else:
                    action = controller.decide(state)

                # Avanzar simulación
                self._sumo.step()
                step_count += 1

                # Leer throughput y conteo de vehículos DESPUÉS del step (valores del paso que acaba de ocurrir)
                post_throughput = self._sumo.get_throughput()
                post_vehicle_count = self._sumo.get_vehicle_count()

                # Actualizar estadísticas
                total_wait_ns += state["wait_ns"]
                total_wait_ew += state["wait_ew"]
                total_throughput += post_throughput

                # Construir payload de métricas
                payload = {
                    **state,
                    "throughput": post_throughput,
                    "vehicle_count": post_vehicle_count,
                    "action": action,
                    "algorithm": algorithm,
                    "flow_level": flow_level,
                    "avg_wait_ns": total_wait_ns / max(1, step_count),
                    "avg_wait_ew": total_wait_ew / max(1, step_count),
                    "total_throughput": total_throughput,
                    "progress": step_count / max_steps,
                }

                # Guardar CSV cada N pasos
                if step_count % config.EXPORT_INTERVAL == 0:
                    csv_writer.writerow({
                        "step": state["step"],
                        "phase": state["phase"],
                        "phase_duration": state["phase_duration"],
                        "queue_ns": round(state["queue_ns"], 2),
                        "queue_ew": round(state["queue_ew"], 2),
                        "wait_ns": round(state["wait_ns"], 2),
                        "wait_ew": round(state["wait_ew"], 2),
                        "throughput": post_throughput,
                        "vehicle_count": post_vehicle_count,
                        "action": action,
                    })

                # Emitir vía SocketIO (cada 5 pasos para no saturar)
                if step_count % 5 == 0 and self.socketio:
                    self.socketio.emit("sim_step", payload)

                # Callback opcional
                if on_step:
                    on_step(payload)

                self._metrics_buffer.append(payload)
                if len(self._metrics_buffer) > 1000:
                    self._metrics_buffer = self._metrics_buffer[-500:]

        finally:
            csv_file.close()
            self._sumo.stop()

        # Resumen final
        summary = {
            "algorithm": algorithm,
            "flow_level": flow_level,
            "total_steps": step_count,
            "avg_wait_ns": total_wait_ns / max(1, step_count),
            "avg_wait_ew": total_wait_ew / max(1, step_count),
            "avg_wait_total": (total_wait_ns + total_wait_ew) / max(1, step_count),
            "total_throughput": total_throughput,
            "throughput_per_min": total_throughput / max(1, step_count / 60),
            "csv_path": csv_path,
        }

        logger.info(f"Simulación finalizada: {summary}")
        if self.socketio:
            self.socketio.emit("sim_finished", summary)

        return summary

    def get_recent_metrics(self, n: int = 100) -> List[Dict]:
        return self._metrics_buffer[-n:]


# ══════════════════════════════════════════════════════════════════════════════
# COMPARADOR DE ALGORITMOS
# ══════════════════════════════════════════════════════════════════════════════

class AlgorithmComparer:
    """Ejecuta múltiples algoritmos y compara sus resultados."""

    def __init__(self, socketio=None, gestor_ppo: Optional[GestorPPO] = None):
        self.socketio = socketio
        self.gestor_ppo = gestor_ppo
        self._results: Dict = {}
        self._running = False
        self._thread: Optional[threading.Thread] = None

    @property
    def is_running(self) -> bool:
        return self._running

    def start_comparison(self, algorithms: List[str], flow_level: str = "normal",
                          duration: int = 600):
        """Ejecuta comparación en hilo separado."""
        if self._running:
            return

        def run():
            self._running = True
            self._results = {}
            try:
                self._compare(algorithms, flow_level, duration)
            except Exception as e:
                logger.error(f"Error en comparación: {e}", exc_info=True)
                if self.socketio:
                    self.socketio.emit("compare_error", {"error": str(e)})
            finally:
                self._running = False

        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()

    def _compare(self, algorithms: List[str], flow_level: str, duration: int):
        multiplier = config.FLOW_MULTIPLIERS.get(flow_level, 1.0)

        if self.socketio:
            self.socketio.emit("compare_started", {
                "algorithms": algorithms,
                "flow_level": flow_level,
                "duration": duration,
            })

        for algo in algorithms:
            logger.info(f"Comparando: {algo}")
            if self.socketio:
                self.socketio.emit("compare_progress", {"current": algo})

            label = f"cmp_{algo}_{int(time.time())}"
            sumo = SumoInterface(flow_multiplier=multiplier, label=label)

            started = sumo.start()
            if not started:
                logger.error(f"No se pudo iniciar SUMO para {algo}")
                continue

            if algo == "rl":
                if self.gestor_ppo is None:
                    sumo.stop()
                    continue
                controller = RLController(sumo, self.gestor_ppo)
            else:
                controller = get_controller(algo, sumo)

            steps = 0
            total_wait = 0.0
            total_wait_ns = 0.0
            total_wait_ew = 0.0
            throughput = 0
            phase_changes = 0

            while not sumo.is_done() and steps < duration:
                state = sumo.get_full_state()
                action = controller.decide(state)
                sumo.step()
                steps += 1
                # Throughput leído después del step para capturar el paso que acaba de ocurrir
                post_tp = sumo.get_throughput()
                total_wait += state["wait_ns"] + state["wait_ew"]
                total_wait_ns += state["wait_ns"]
                total_wait_ew += state["wait_ew"]
                throughput += post_tp
                if action == 1:
                    phase_changes += 1

            sumo.stop()

            result = {
                "algorithm": algo,
                "avg_wait": total_wait / max(1, steps),
                "avg_wait_ns": total_wait_ns / max(1, steps),
                "avg_wait_ew": total_wait_ew / max(1, steps),
                "total_throughput": throughput,
                "throughput_per_min": throughput / max(1, steps / 60),
                "phase_changes": phase_changes,
                "steps": steps,
            }
            self._results[algo] = result

            if self.socketio:
                self.socketio.emit("compare_result", result)

        if self.socketio:
            self.socketio.emit("compare_finished", {
                "results": list(self._results.values())
            })

    def get_results(self) -> Dict:
        return self._results