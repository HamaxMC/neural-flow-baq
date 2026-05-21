"""
Neural Flow Baq - Interfaz SUMO (TraCI)
Maneja toda la comunicación con el simulador SUMO en tiempo real.
"""

import os
import sys
import subprocess
import socket
import time
import random
import logging
from typing import Dict, List, Optional, Tuple

import config

logger = logging.getLogger(__name__)


def _find_traci():
    """Intenta importar traci desde varias rutas conocidas."""
    # 1) Ya disponible en PYTHONPATH
    try:
        import traci
        return traci
    except ImportError:
        pass

    # 2) Desde SUMO_HOME
    sumo_home = os.environ.get("SUMO_HOME", "/usr/share/sumo")
    tools_path = os.path.join(sumo_home, "tools")
    if os.path.isdir(tools_path) and tools_path not in sys.path:
        sys.path.insert(0, tools_path)
    try:
        import traci
        return traci
    except ImportError:
        pass

    # 3) Rutas comunes en Linux/Mac/Windows
    common_paths = [
        "/usr/share/sumo/tools",
        "/opt/sumo/tools",
        "/usr/local/share/sumo/tools",
        "C:/Program Files (x86)/Eclipse/Sumo/tools",
        "C:/sumo/tools",
    ]
    for p in common_paths:
        if os.path.isdir(p) and p not in sys.path:
            sys.path.insert(0, p)
        try:
            import traci
            return traci
        except ImportError:
            continue

    raise ImportError(
        "No se pudo importar TraCI. Asegúrate de que SUMO_HOME esté configurado "
        "o agrega el directorio 'tools' de SUMO a PYTHONPATH."
    )


traci = _find_traci()


def _free_port(base: int = 8813) -> int:
    """Busca un puerto TCP libre a partir de base."""
    for port in range(base, base + 100):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("", port))
                return port
            except OSError:
                continue
    return base


class SumoInterface:
    """Interfaz de alto nivel entre Python y SUMO vía TraCI."""

    def __init__(self, flow_multiplier: float = 1.0, use_gui: bool = False, label: Optional[str] = None):
        self.flow_multiplier = flow_multiplier
        self.use_gui = use_gui
        self.label = label or f"sim_{random.randint(1000, 9999)}"
        self._process: Optional[subprocess.Popen] = None
        self._port: int = 8813
        self._connected: bool = False
        self._step: int = 0
        self._current_phase: int = 0   # 0 = NS verde, 1 = EW verde
        self._phase_start: int = 0

    # ──────────────────────────────────────────────────────────────────────────
    # CICLO DE VIDA
    # ──────────────────────────────────────────────────────────────────────────

    def start(self):
        """Inicia SUMO y abre la conexión TraCI."""
        if self._connected:
            self.stop()

        self._port = _free_port(config.SIM_PORT_BASE)
        self._step = 0
        self._current_phase = 0
        self._phase_start = 0

        routes_xml = self._generate_routes()
        routes_path = os.path.join(config.SUMO_CONFIG_DIR, f"routes_{self.label}.rou.xml")
        with open(routes_path, "w") as f:
            f.write(routes_xml)

        binary = config.SUMO_GUI_BINARY if self.use_gui else config.SUMO_BINARY
        cmd = [
            binary,
            "-c", config.SUMO_CFG,
            "--route-files", routes_path,
            "--remote-port", str(self._port),
            "--step-length", str(config.SIM_STEP_LENGTH),
            "--no-warnings", "true",
            "--no-step-log", "true",
            "--quit-on-end", "true",
        ]

        logger.info(f"[{self.label}] Iniciando SUMO en puerto {self._port}")

        # En Windows ocultar la ventana de consola que abre SUMO
        # Capturar stderr para diagnóstico en caso de fallo
        import tempfile
        _stderr_file = tempfile.TemporaryFile()
        popen_kwargs = {
            "stdout": subprocess.DEVNULL,
            "stderr": _stderr_file,
        }
        if sys.platform == "win32":
            popen_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

        self._process = subprocess.Popen(cmd, **popen_kwargs)

        # Esperar a que SUMO abra el puerto TraCI
        # Windows puede tardar más → 60 intentos × 0.5 s = 30 s máx.
        max_retries = 60
        wait_secs   = 0.5
        for attempt in range(max_retries):
            time.sleep(wait_secs)
            # Verificar que el proceso sigue vivo
            if self._process.poll() is not None:
                _stderr_file.seek(0)
                _err_out = _stderr_file.read(2000).decode(errors="replace")
                logger.error(f"[{self.label}] SUMO terminó inesperadamente (código {self._process.returncode}): {_err_out}")
                _stderr_file.close()
                self.stop()
                return False
            try:
                traci.init(self._port, numRetries=0, label=self.label)
                self._connected = True
                logger.info(f"[{self.label}] Conectado a SUMO ✓ (intento {attempt + 1})")
                return True
            except Exception:
                continue

        logger.error(f"[{self.label}] No se pudo conectar a SUMO tras {max_retries * wait_secs:.0f}s")
        self.stop()
        return False

    def stop(self):
        """Cierra la conexión TraCI y termina el proceso SUMO."""
        if self._connected:
            try:
                traci.switch(self.label)
                traci.close()
            except Exception:
                pass
            self._connected = False

        if self._process:
            try:
                self._process.terminate()
                self._process.wait(timeout=5)
            except Exception:
                try:
                    self._process.kill()
                except Exception:
                    pass
            self._process = None

        # Limpiar archivo de rutas temporal
        routes_path = os.path.join(config.SUMO_CONFIG_DIR, f"routes_{self.label}.rou.xml")
        try:
            os.remove(routes_path)
        except Exception:
            pass

    def is_done(self) -> bool:
        """Retorna True si la simulación terminó."""
        if not self._connected:
            return True
        try:
            traci.switch(self.label)
            return traci.simulation.getMinExpectedNumber() == 0 or self._step >= config.SIM_DURATION
        except Exception:
            return True

    # ──────────────────────────────────────────────────────────────────────────
    # CONTROL DEL SEMÁFORO
    # ──────────────────────────────────────────────────────────────────────────

    def set_phase(self, phase: int):
        """Establece la fase del semáforo (0=NS verde, 1=EW verde)."""
        if not self._connected:
            return
        try:
            traci.switch(self.label)
            # Fase SUMO: 0=NS verde, 1=NS amarillo, 2=EW verde, 3=EW amarillo
            sumo_phase = phase * 2   # 0 -> 0, 1 -> 2
            traci.trafficlight.setPhase(config.TRAFFIC_LIGHT_ID, sumo_phase)
            if phase != self._current_phase:
                self._current_phase = phase
                self._phase_start = self._step
        except Exception as e:
            logger.debug(f"Error set_phase: {e}")

    def set_yellow_then_green(self, new_phase: int):
        """Activa amarillo brevemente antes de cambiar a nueva fase verde."""
        if not self._connected:
            return
        try:
            traci.switch(self.label)
            yellow_phase = self._current_phase * 2 + 1   # 1 o 3
            traci.trafficlight.setPhase(config.TRAFFIC_LIGHT_ID, yellow_phase)
            # El controlador debe esperar config.YELLOW_TIME pasos antes de llamar set_phase
        except Exception as e:
            logger.debug(f"Error yellow: {e}")

    def get_current_phase(self) -> int:
        """Retorna la fase lógica actual (0=NS, 1=EW)."""
        return self._current_phase

    def get_phase_duration(self) -> int:
        """Segundos en la fase actual."""
        return self._step - self._phase_start

    # ──────────────────────────────────────────────────────────────────────────
    # LECTURA DE ESTADO
    # ──────────────────────────────────────────────────────────────────────────

    def get_queue_lengths(self) -> Dict[str, float]:
        """Longitud de cola normalizada por carril (NS y EW)."""
        if not self._connected:
            return {"NS": 0.0, "EW": 0.0}
        try:
            traci.switch(self.label)
            ns_queue = sum(traci.lane.getLastStepHaltingNumber(l) for l in config.NS_LANES)
            ew_queue = sum(traci.lane.getLastStepHaltingNumber(l) for l in config.EW_LANES)
            return {
                "NS": ns_queue,
                "EW": ew_queue,
            }
        except Exception:
            return {"NS": 0.0, "EW": 0.0}

    def get_waiting_times(self) -> Dict[str, float]:
        """Tiempo de espera acumulado total por dirección (segundos)."""
        if not self._connected:
            return {"NS": 0.0, "EW": 0.0}
        try:
            traci.switch(self.label)
            ns_wait = sum(traci.lane.getWaitingTime(l) for l in config.NS_LANES)
            ew_wait = sum(traci.lane.getWaitingTime(l) for l in config.EW_LANES)
            return {"NS": ns_wait, "EW": ew_wait}
        except Exception:
            return {"NS": 0.0, "EW": 0.0}

    def get_throughput(self) -> int:
        """Vehículos que cruzaron la intersección en el último paso."""
        if not self._connected:
            return 0
        try:
            traci.switch(self.label)
            return traci.simulation.getArrivedNumber()
        except Exception:
            return 0

    def get_vehicle_count(self) -> int:
        """Vehículos activos en la simulación."""
        if not self._connected:
            return 0
        try:
            traci.switch(self.label)
            return traci.vehicle.getIDCount()
        except Exception:
            return 0

    def get_arrival_rates(self) -> Dict[str, float]:
        """Tasa de llegada (veh/min) por dirección estimada."""
        if not self._connected:
            return {"NS": 0.0, "EW": 0.0}
        try:
            traci.switch(self.label)
            ns = sum(traci.lane.getLastStepVehicleNumber(l) for l in config.NS_LANES)
            ew = sum(traci.lane.getLastStepVehicleNumber(l) for l in config.EW_LANES)
            return {"NS": float(ns), "EW": float(ew)}
        except Exception:
            return {"NS": 0.0, "EW": 0.0}

    def get_full_state(self) -> Dict:
        """Estado completo de la intersección en el paso actual."""
        queues = self.get_queue_lengths()
        waits = self.get_waiting_times()
        return {
            "step": self._step,
            "phase": self._current_phase,
            "phase_duration": self.get_phase_duration(),
            "queue_ns": queues["NS"],
            "queue_ew": queues["EW"],
            "wait_ns": waits["NS"],
            "wait_ew": waits["EW"],
            "throughput": self.get_throughput(),
            "vehicle_count": self.get_vehicle_count(),
        }

    # ──────────────────────────────────────────────────────────────────────────
    # PASO DE SIMULACIÓN
    # ──────────────────────────────────────────────────────────────────────────

    def step(self):
        """Avanza la simulación un paso."""
        if not self._connected:
            return
        try:
            traci.switch(self.label)
            traci.simulationStep()
            self._step += 1
        except Exception as e:
            logger.debug(f"Error en step: {e}")
            self._connected = False

    # ──────────────────────────────────────────────────────────────────────────
    # GENERACIÓN DE RUTAS
    # ──────────────────────────────────────────────────────────────────────────

    def _generate_routes(self) -> str:
        """Genera el XML de rutas con el multiplicador de flujo aplicado."""
        flows = config.BASE_FLOW
        m = self.flow_multiplier

        return f"""<?xml version="1.0" encoding="UTF-8"?>
<routes xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
        xsi:noNamespaceSchemaLocation="http://sumo.dlr.de/xsd/routes_file.xsd">

    <vType id="car" accel="2.6" decel="4.5" sigma="0.5" length="5.0" minGap="2.5" maxSpeed="13.89" guiShape="passenger"/>
    <vType id="truck" accel="1.3" decel="3.5" sigma="0.4" length="12.0" minGap="3.5" maxSpeed="11.11" guiShape="truck"/>

    <route id="route_NS" edges="NS NS_out"/>
    <route id="route_SN" edges="SN SN_out"/>
    <route id="route_EW" edges="EW EW_out"/>
    <route id="route_WE" edges="WE WE_out"/>

    <flow id="flow_NS_car"   type="car"   route="route_NS" begin="0" end="3600" vehsPerHour="{int(flows['NS_car']*m)}"   departLane="random" departSpeed="random"/>
    <flow id="flow_SN_car"   type="car"   route="route_SN" begin="0" end="3600" vehsPerHour="{int(flows['SN_car']*m)}"   departLane="random" departSpeed="random"/>
    <flow id="flow_EW_car"   type="car"   route="route_EW" begin="0" end="3600" vehsPerHour="{int(flows['EW_car']*m)}"   departLane="random" departSpeed="random"/>
    <flow id="flow_WE_car"   type="car"   route="route_WE" begin="0" end="3600" vehsPerHour="{int(flows['WE_car']*m)}"   departLane="random" departSpeed="random"/>
    <flow id="flow_NS_truck" type="truck" route="route_NS" begin="0" end="3600" vehsPerHour="{int(flows['NS_truck']*m)}" departLane="random" departSpeed="random"/>
    <flow id="flow_SN_truck" type="truck" route="route_SN" begin="0" end="3600" vehsPerHour="{int(flows['SN_truck']*m)}" departLane="random" departSpeed="random"/>
    <flow id="flow_EW_truck" type="truck" route="route_EW" begin="0" end="3600" vehsPerHour="{int(flows['EW_truck']*m)}" departLane="random" departSpeed="random"/>
    <flow id="flow_WE_truck" type="truck" route="route_WE" begin="0" end="3600" vehsPerHour="{int(flows['WE_truck']*m)}" departLane="random" departSpeed="random"/>

</routes>"""