"""
Neural Flow Baq - Entorno Gymnasium y Gestor PPO
Implementa el entorno de RL y el entrenamiento curricular con stable-baselines3
"""

import os
import time
import logging
import threading
import numpy as np
from typing import Callable, Dict, List, Optional, Tuple, Any

import gymnasium as gym
from gymnasium import spaces

try:
    from stable_baselines3 import PPO
    from stable_baselines3.common.callbacks import BaseCallback
    from stable_baselines3.common.monitor import Monitor
    SB3_AVAILABLE = True
except ImportError:
    SB3_AVAILABLE = False
    logging.warning("stable-baselines3 no disponible. Instala con: pip install stable-baselines3")

import config
from sumo_interface import SumoInterface

logger = logging.getLogger(__name__)


# ══════════════════════════════════════════════════════════════════════════════
# ENTORNO GYMNASIUM
# ══════════════════════════════════════════════════════════════════════════════

class AmbientePPO(gym.Env):
    """
    Entorno Gymnasium para control de semáforos con PPO.

    Espacio de observación (6 variables):
        [0] Cola NS normalizada          (0-1)
        [1] Cola EW normalizada          (0-1)
        [2] Espera acumulada NS norm.    (0-1)
        [3] Espera acumulada EW norm.    (0-1)
        [4] Fase actual                  (0=NS, 1=EW)
        [5] Tiempo en fase actual norm.  (0-1)

    Espacio de acción:
        Discreto(2): 0=mantener fase, 1=cambiar fase
    """

    metadata = {"render_modes": []}

    def __init__(self, flow_multiplier: float = 1.0, episode_steps: int = None):
        super().__init__()
        self.flow_multiplier = flow_multiplier
        self.episode_steps = episode_steps or config.STEPS_PER_EPISODE

        self.observation_space = spaces.Box(
            low=np.zeros(6, dtype=np.float32),
            high=np.ones(6, dtype=np.float32),
            dtype=np.float32,
        )
        self.action_space = spaces.Discrete(2)

        self.sumo: Optional[SumoInterface] = None
        self._step_count = 0
        self._in_yellow = False
        self._yellow_counter = 0
        self._pending_phase: Optional[int] = None
        self._prev_total_wait = 0.0
        self._total_reward = 0.0
        self._phase_changes = 0
        self._episode_throughput = 0

        # Máximos para normalización
        self._max_queue = 50.0
        self._max_wait = config.MAX_EXPECTED_WAIT

    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        if self.sumo is not None:
            self.sumo.stop()

        label = f"ppo_{int(time.time() * 1000) % 100000}"
        self.sumo = SumoInterface(flow_multiplier=self.flow_multiplier, label=label)

        started = self.sumo.start()
        if not started:
            raise RuntimeError("No se pudo iniciar SUMO para el entorno PPO")

        self._step_count = 0
        self._in_yellow = False
        self._yellow_counter = 0
        self._pending_phase = None
        self._prev_total_wait = 0.0
        self._total_reward = 0.0
        self._phase_changes = 0
        self._episode_throughput = 0

        obs = self._get_obs()
        return obs, {}

    def step(self, action: int):
        assert self.sumo is not None, "Llama reset() antes de step()"

        # Gestión de amarillo
        if self._in_yellow:
            self._yellow_counter += 1
            if self._yellow_counter >= config.YELLOW_TIME:
                self._in_yellow = False
                self._yellow_counter = 0
                if self._pending_phase is not None:
                    self.sumo.set_phase(self._pending_phase)
                    self._pending_phase = None
            effective_action = 0
        else:
            effective_action = action
            if effective_action == 1:
                dur = self.sumo.get_phase_duration()
                if dur >= config.MIN_GREEN:
                    current = self.sumo.get_current_phase()
                    new_phase = 1 - current
                    self.sumo.set_yellow_then_green(new_phase)
                    self._in_yellow = True
                    self._yellow_counter = 0
                    self._pending_phase = new_phase
                    self._phase_changes += 1
                else:
                    effective_action = 0

        self.sumo.step()
        self._step_count += 1
        self._episode_throughput += self.sumo.get_throughput()

        obs = self._get_obs()
        reward = self._compute_reward()
        self._total_reward += reward

        terminated = self.sumo.is_done() or self._step_count >= self.episode_steps
        truncated = False

        info = {
            "step": self._step_count,
            "total_reward": self._total_reward,
            "phase_changes": self._phase_changes,
            "throughput": self._episode_throughput,
        }

        return obs, reward, terminated, truncated, info

    def close(self):
        if self.sumo is not None:
            self.sumo.stop()
            self.sumo = None

    def _get_obs(self) -> np.ndarray:
        if self.sumo is None:
            return np.zeros(6, dtype=np.float32)

        state = self.sumo.get_full_state()
        q_ns = min(state["queue_ns"] / self._max_queue, 1.0)
        q_ew = min(state["queue_ew"] / self._max_queue, 1.0)
        w_ns = min(state["wait_ns"] / (self._max_wait * 6), 1.0)
        w_ew = min(state["wait_ew"] / (self._max_wait * 6), 1.0)
        phase = float(state["phase"])
        phase_dur = min(state["phase_duration"] / config.MAX_GREEN, 1.0)

        return np.array([q_ns, q_ew, w_ns, w_ew, phase, phase_dur], dtype=np.float32)

    def _compute_reward(self) -> float:
        if self.sumo is None:
            return 0.0

        queues = self.sumo.get_queue_lengths()
        waits = self.sumo.get_waiting_times()

        total_wait = waits["NS"] + waits["EW"]
        wait_penalty = -(total_wait / config.MAX_EXPECTED_WAIT)

        # Penalización por desequilibrio
        q_ns, q_ew = queues["NS"], queues["EW"]
        total_q = q_ns + q_ew
        imbalance = abs(q_ns - q_ew) / max(1.0, total_q)
        imbalance_penalty = -imbalance * config.REWARD_WEIGHTS["imbalance_penalty"]

        # Bonus por mejora
        improvement = max(0.0, self._prev_total_wait - total_wait) / max(1.0, config.MAX_EXPECTED_WAIT)
        improvement_bonus = improvement * config.REWARD_WEIGHTS["improvement_bonus"]

        self._prev_total_wait = total_wait

        reward = (wait_penalty * config.REWARD_WEIGHTS["wait_penalty"] +
                  imbalance_penalty +
                  improvement_bonus)

        return float(np.clip(reward, -10.0, 2.0))


# ══════════════════════════════════════════════════════════════════════════════
# CALLBACK DE MÉTRICAS
# ══════════════════════════════════════════════════════════════════════════════

class CallbackMetricas(BaseCallback):
    """Callback que recopila métricas por episodio y las envía al gestor."""

    def __init__(self, on_episode_end: Callable, verbose: int = 0):
        super().__init__(verbose)
        self.on_episode_end = on_episode_end
        self._episode_rewards: List[float] = []
        self._current_episode_reward = 0.0
        self._episode_count = 0

    def _on_step(self) -> bool:
        reward = self.locals.get("rewards", [0])[0]
        self._current_episode_reward += reward

        dones = self.locals.get("dones", [False])
        if dones[0]:
            self._episode_count += 1
            infos = self.locals.get("infos", [{}])
            info = infos[0] if infos else {}

            episode_data = {
                "episode": int(self._episode_count),
                "reward": float(self._current_episode_reward),
                "throughput": int(info.get("throughput", 0)),
                "phase_changes": int(info.get("phase_changes", 0)),
            }
            self._episode_rewards.append(self._current_episode_reward)
            self._current_episode_reward = 0.0
            self.on_episode_end(episode_data)

        return True   # continuar entrenamiento


# ══════════════════════════════════════════════════════════════════════════════
# GESTOR PPO
# ══════════════════════════════════════════════════════════════════════════════

class GestorPPO:
    """
    Gestiona el entrenamiento curricular PPO y la inferencia del agente.
    """

    def __init__(self, socketio=None):
        self.socketio = socketio
        self.model: Optional["PPO"] = None
        self.model_path = os.path.join(config.MODELS_DIR, "ppo_neural_flow_baq")
        self._training = False
        self._training_thread: Optional[threading.Thread] = None
        self._metrics_history: List[Dict] = []
        self._current_phase_name = ""
        self._total_episodes_done = 0
        self._stop_requested = False

    @property
    def is_training(self) -> bool:
        return self._training

    @property
    def is_trained(self) -> bool:
        return self.model is not None or os.path.exists(self.model_path + ".zip")

    def start_training(self, on_progress: Callable = None):
        """Inicia el entrenamiento en un hilo separado."""
        if not SB3_AVAILABLE:
            raise RuntimeError("stable-baselines3 no está instalado.")
        if self._training:
            raise RuntimeError("Ya hay un entrenamiento en curso.")

        self._stop_requested = False
        self._metrics_history = []
        self._total_episodes_done = 0

        def run():
            self._training = True
            try:
                self._train_curricular(on_progress)
            except Exception as e:
                logger.error(f"Error en entrenamiento: {e}", exc_info=True)
                if self.socketio:
                    self.socketio.emit("training_error", {"error": str(e)})
            finally:
                self._training = False

        self._training_thread = threading.Thread(target=run, daemon=True)
        self._training_thread.start()

    def stop_training(self):
        """Solicita detener el entrenamiento."""
        self._stop_requested = True

    def _train_curricular(self, on_progress: Callable = None):
        """Ejecuta las 3 fases del aprendizaje curricular."""
        logger.info("Iniciando entrenamiento curricular PPO...")

        for phase_idx, phase_cfg in enumerate(config.CURRICULUM):
            if self._stop_requested:
                break

            self._current_phase_name = phase_cfg["name"]
            multiplier = phase_cfg["multiplier"]
            episodes = phase_cfg["episodes"]
            total_steps = episodes * config.STEPS_PER_EPISODE

            logger.info(f"\n{'='*50}")
            logger.info(f"  {phase_cfg['name']}")
            logger.info(f"  Multiplicador: {multiplier}x | Episodios: {episodes}")
            logger.info(f"{'='*50}")

            if self.socketio:
                self.socketio.emit("training_phase", {
                    "phase": phase_idx + 1,
                    "name": phase_cfg["name"],
                    "multiplier": multiplier,
                    "episodes": episodes,
                })

            env = AmbientePPO(flow_multiplier=multiplier)
            env = Monitor(env)

            def episode_callback(data: Dict):
                self._total_episodes_done += 1
                data["total_episodes"] = self._total_episodes_done
                data["curriculum_phase"] = phase_idx + 1
                data["phase_name"] = self._current_phase_name
                self._metrics_history.append(data)

                if self.socketio:
                    self.socketio.emit("training_episode", data)
                if on_progress:
                    on_progress(data)

                logger.info(
                    f"[{self._current_phase_name}] Ep {self._total_episodes_done} | "
                    f"Reward: {data['reward']:.2f} | "
                    f"Throughput: {data['throughput']}"
                )

                # Checkpoint periódico
                ckpt_every = getattr(config, "CHECKPOINT_EVERY_EPISODES", 0)
                if ckpt_every > 0 and self._total_episodes_done % ckpt_every == 0:
                    ckpt_path = os.path.join(
                        config.MODELS_DIR,
                        f"ppo_checkpoint_ep{self._total_episodes_done}"
                    )
                    self.model.save(ckpt_path)
                    logger.info(f"Checkpoint guardado: {ckpt_path}.zip")
                    if self.socketio:
                        self.socketio.emit("training_checkpoint", {
                            "episode": self._total_episodes_done,
                            "path": ckpt_path + ".zip",
                            "reward": data["reward"],
                        })

            callback = CallbackMetricas(on_episode_end=episode_callback)

            if self.model is None:
                # Primer fase: crear modelo
                self.model = PPO(
                    "MlpPolicy",
                    env,
                    verbose=0,
                    **config.PPO_CONFIG,
                )
                device = next(self.model.policy.parameters()).device
                logger.info(f"Modelo PPO en dispositivo: {device}")
            else:
                # Fases siguientes: continuar con nuevo entorno
                self.model.set_env(env)

            self.model.learn(
                total_timesteps=total_steps,
                callback=callback,
                reset_num_timesteps=(phase_idx == 0),
                progress_bar=False,
            )

            env.close()

            if self._stop_requested:
                break

        # Guardar modelo
        if self.model is not None:
            self.model.save(self.model_path)
            logger.info(f"Modelo guardado en: {self.model_path}.zip")
            if self.socketio:
                self.socketio.emit("training_complete", {
                    "model_path": self.model_path + ".zip",
                    "total_episodes": self._total_episodes_done,
                    "metrics": self._metrics_history[-20:],
                })

    def load_model(self) -> bool:
        """Carga el modelo entrenado desde disco."""
        model_file = self.model_path + ".zip"
        if not os.path.exists(model_file):
            return False
        try:
            self.model = PPO.load(model_file)
            logger.info(f"Modelo cargado: {model_file}")
            return True
        except Exception as e:
            logger.error(f"Error cargando modelo: {e}")
            return False

    def predict(self, obs: np.ndarray) -> int:
        """Infiere la acción dado un estado observado."""
        if self.model is None:
            if not self.load_model():
                return 0
        action, _ = self.model.predict(obs, deterministic=True)
        return int(action)

    def get_metrics_history(self) -> List[Dict]:
        return self._metrics_history


# ══════════════════════════════════════════════════════════════════════════════
# CONTROLADOR RL (wrapper para usar en simulación)
# ══════════════════════════════════════════════════════════════════════════════

class RLController:
    """Wrapper que usa el agente PPO entrenado como controlador de semáforo."""

    def __init__(self, sumo: SumoInterface, gestor: GestorPPO):
        self.sumo = sumo
        self.gestor = gestor
        self._in_yellow = False
        self._yellow_counter = 0
        self._pending_phase: Optional[int] = None
        self._phase_changes = 0
        self._max_queue = 50.0
        self._max_wait = config.MAX_EXPECTED_WAIT * 6

    def _build_obs(self, state: Dict) -> np.ndarray:
        q_ns = min(state["queue_ns"] / self._max_queue, 1.0)
        q_ew = min(state["queue_ew"] / self._max_queue, 1.0)
        w_ns = min(state["wait_ns"] / self._max_wait, 1.0)
        w_ew = min(state["wait_ew"] / self._max_wait, 1.0)
        phase = float(state["phase"])
        phase_dur = min(state["phase_duration"] / config.MAX_GREEN, 1.0)
        return np.array([q_ns, q_ew, w_ns, w_ew, phase, phase_dur], dtype=np.float32)

    def decide(self, state: Dict) -> int:
        if self._in_yellow:
            self._yellow_counter += 1
            if self._yellow_counter >= config.YELLOW_TIME:
                self._in_yellow = False
                self._yellow_counter = 0
                if self._pending_phase is not None:
                    self.sumo.set_phase(self._pending_phase)
                    self._pending_phase = None
            return 0

        obs = self._build_obs(state)
        action = self.gestor.predict(obs)

        if action == 1:
            dur = self.sumo.get_phase_duration()
            if dur >= config.MIN_GREEN:
                current = self.sumo.get_current_phase()
                new_phase = 1 - current
                self.sumo.set_yellow_then_green(new_phase)
                self._in_yellow = True
                self._yellow_counter = 0
                self._pending_phase = new_phase
                self._phase_changes += 1
            else:
                action = 0

        return action