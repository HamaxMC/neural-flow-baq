"""
Neural Flow Baq - Controladores Adaptativos de Semáforos
Implementa: Webster, Max-Pressure, Multi-Objetivo, Fuzzy Logic, Baseline Humano
"""

import math
import logging
from typing import Dict, Any, Optional

import config
from sumo_interface import SumoInterface

logger = logging.getLogger(__name__)


# ══════════════════════════════════════════════════════════════════════════════
# CLASE BASE
# ══════════════════════════════════════════════════════════════════════════════

class BaseController:
    """Clase base para todos los controladores de semáforos."""

    def __init__(self, sumo: SumoInterface):
        self.sumo = sumo
        self._in_yellow = False
        self._yellow_counter = 0
        self._pending_phase: Optional[int] = None
        self._phase_changes = 0
        self._total_steps = 0

    def decide(self, state: Dict) -> int:
        """
        Decide si mantener (0) o cambiar (1) la fase actual.
        Maneja la transición amarilla automáticamente.
        """
        self._total_steps += 1

        if self._in_yellow:
            self._yellow_counter += 1
            if self._yellow_counter >= config.YELLOW_TIME:
                self._in_yellow = False
                self._yellow_counter = 0
                if self._pending_phase is not None:
                    self.sumo.set_phase(self._pending_phase)
                    self._pending_phase = None
            return 0   # mantener durante amarillo

        action = self._compute_action(state)

        if action == 1:  # cambiar
            current = state["phase"]
            new_phase = 1 - current
            min_green = config.MIN_GREEN
            if state["phase_duration"] >= min_green:
                self.sumo.set_yellow_then_green(new_phase)
                self._in_yellow = True
                self._yellow_counter = 0
                self._pending_phase = new_phase
                self._phase_changes += 1
            else:
                action = 0  # forzar mantener si no se cumplió mínimo

        return action

    def _compute_action(self, state: Dict) -> int:
        raise NotImplementedError

    def get_stats(self) -> Dict:
        return {
            "phase_changes": self._phase_changes,
            "total_steps": self._total_steps,
        }


# ══════════════════════════════════════════════════════════════════════════════
# CONTROLADOR WEBSTER
# ══════════════════════════════════════════════════════════════════════════════

class WebsterController(BaseController):
    """
    Fórmula de Webster para duración óptima del ciclo.
    Calcula el tiempo de verde ideal según los flujos de saturación.
    """

    def __init__(self, sumo: SumoInterface):
        super().__init__(sumo)
        self._computed_green_ns = 30
        self._computed_green_ew = 30
        self._arrival_ns = 0
        self._arrival_ew = 0
        self._update_counter = 0

    def _compute_action(self, state: Dict) -> int:
        q_ns = state["queue_ns"]
        q_ew = state["queue_ew"]
        phase = state["phase"]
        duration = state["phase_duration"]

        # Actualizar estimación de flujos cada 30 pasos
        self._update_counter += 1
        if self._update_counter % 30 == 0:
            arrival = self.sumo.get_arrival_rates()
            self._arrival_ns = arrival["NS"]
            self._arrival_ew = arrival["EW"]
            self._update_webster_times()

        target = self._computed_green_ns if phase == 0 else self._computed_green_ew
        target = max(config.MIN_GREEN, min(config.MAX_GREEN, target))

        return 1 if duration >= target else 0

    def _update_webster_times(self):
        """Calcula tiempos de verde según Webster."""
        s = config.WEBSTER_SATURATION_FLOW / 3600  # veh/s por carril
        L = config.WEBSTER_LOST_TIME
        n_lanes = 3  # carriles por dirección

        y_ns = (self._arrival_ns / 3600) / (s * n_lanes) if s * n_lanes > 0 else 0.3
        y_ew = (self._arrival_ew / 3600) / (s * n_lanes) if s * n_lanes > 0 else 0.3

        y_total = y_ns + y_ew
        if y_total <= 0 or y_total >= 1:
            y_total = 0.6

        # Ciclo óptimo de Webster
        C = (1.5 * L + 5) / max(0.01, 1 - y_total)
        C = max(30, min(150, C))

        # Tiempo de verde proporcional al flujo
        effective_green = C - L
        if (y_ns + y_ew) > 0:
            self._computed_green_ns = effective_green * y_ns / (y_ns + y_ew)
            self._computed_green_ew = effective_green * y_ew / (y_ns + y_ew)
        else:
            self._computed_green_ns = effective_green / 2
            self._computed_green_ew = effective_green / 2


# ══════════════════════════════════════════════════════════════════════════════
# CONTROLADOR MAX-PRESSURE
# ══════════════════════════════════════════════════════════════════════════════

class MaxPressureController(BaseController):
    """
    Max-Pressure: cambia la fase hacia la dirección con mayor presión de cola.
    Presión = diferencia entre cola entrante y saliente.
    """

    def __init__(self, sumo: SumoInterface):
        super().__init__(sumo)
        self._min_cycle = 15

    def _compute_action(self, state: Dict) -> int:
        phase = state["phase"]
        duration = state["phase_duration"]
        q_ns = state["queue_ns"]
        q_ew = state["queue_ew"]

        if duration < self._min_cycle:
            return 0

        # Presión de la dirección en rojo (la que espera)
        pressure_current = q_ns if phase == 0 else q_ew
        pressure_waiting = q_ew if phase == 0 else q_ns

        # Cambiar si la espera tiene más presión
        if pressure_waiting > pressure_current * 1.1:
            return 1
        return 0


# ══════════════════════════════════════════════════════════════════════════════
# CONTROLADOR MULTI-OBJETIVO
# ══════════════════════════════════════════════════════════════════════════════

class MultiObjectiveController(BaseController):
    """
    Combina cola, tiempo de espera y tasa de llegada con pesos configurables.
    Toma la decisión optimizando una función objetivo ponderada.
    """

    def __init__(self, sumo: SumoInterface):
        super().__init__(sumo)
        self.w = config.MULTI_OBJ_WEIGHTS

    def _compute_action(self, state: Dict) -> int:
        phase = state["phase"]
        duration = state["phase_duration"]

        if duration < config.MIN_GREEN:
            return 0
        if duration >= config.MAX_GREEN:
            return 1

        arrival = self.sumo.get_arrival_rates()
        q_ns = state["queue_ns"]
        q_ew = state["queue_ew"]
        w_ns = state["wait_ns"]
        w_ew = state["wait_ew"]

        # Score para NS
        score_ns = (self.w["queue"] * q_ns +
                    self.w["wait"] * w_ns / max(1, config.MAX_EXPECTED_WAIT) +
                    self.w["arrival_rate"] * arrival["NS"] / 10.0)

        # Score para EW
        score_ew = (self.w["queue"] * q_ew +
                    self.w["wait"] * w_ew / max(1, config.MAX_EXPECTED_WAIT) +
                    self.w["arrival_rate"] * arrival["EW"] / 10.0)

        # Cambiar si la dirección en rojo tiene mayor score
        waiting_score = score_ew if phase == 0 else score_ns
        current_score = score_ns if phase == 0 else score_ew

        if waiting_score > current_score * 1.15:
            return 1
        return 0


# ══════════════════════════════════════════════════════════════════════════════
# CONTROLADOR FUZZY LOGIC
# ══════════════════════════════════════════════════════════════════════════════

class FuzzyController(BaseController):
    """
    Control difuso: las variables lingüísticas representan colas y esperas.
    Las reglas difusas determinan la urgencia de cambio de fase.
    """

    def __init__(self, sumo: SumoInterface):
        super().__init__(sumo)

    def _fuzzify_queue(self, q: float) -> Dict[str, float]:
        """Fuzzifica la longitud de cola en categorías lingüísticas."""
        low = max(0.0, min(1.0, (config.FUZZY_THRESHOLD_LOW - q) / config.FUZZY_THRESHOLD_LOW))
        medium = 0.0
        if config.FUZZY_THRESHOLD_LOW <= q <= config.FUZZY_THRESHOLD_HIGH:
            mid = (config.FUZZY_THRESHOLD_LOW + config.FUZZY_THRESHOLD_HIGH) / 2
            medium = 1.0 - abs(q - mid) / ((config.FUZZY_THRESHOLD_HIGH - config.FUZZY_THRESHOLD_LOW) / 2)
        high = max(0.0, min(1.0, (q - config.FUZZY_THRESHOLD_HIGH) / config.FUZZY_THRESHOLD_HIGH))
        return {"low": low, "medium": medium, "high": high}

    def _fuzzify_time(self, t: float) -> Dict[str, float]:
        """Fuzzifica el tiempo en verde en categorías."""
        short = max(0.0, min(1.0, (config.MIN_GREEN * 2 - t) / config.MIN_GREEN))
        long_val = max(0.0, min(1.0, (t - config.MIN_GREEN * 2) / config.MIN_GREEN))
        return {"short": short, "long": long_val}

    def _defuzzify(self, urgency: float) -> int:
        """Convierte urgencia difusa en acción binaria."""
        return 1 if urgency > 0.55 else 0

    def _compute_action(self, state: Dict) -> int:
        phase = state["phase"]
        duration = state["phase_duration"]

        if duration < config.MIN_GREEN:
            return 0

        q_current = state["queue_ns"] if phase == 0 else state["queue_ew"]
        q_waiting = state["queue_ew"] if phase == 0 else state["queue_ns"]

        fq_c = self._fuzzify_queue(q_current)
        fq_w = self._fuzzify_queue(q_waiting)
        ft = self._fuzzify_time(duration)

        # Reglas difusas (sistema Mamdani simplificado)
        rules = []
        # Si cola espera es ALTA y cola actual es BAJA → urgencia ALTA
        rules.append(min(fq_w["high"], fq_c["low"]) * 0.9)
        # Si cola espera es ALTA y tiempo es LARGO → urgencia ALTA
        rules.append(min(fq_w["high"], ft["long"]) * 0.85)
        # Si cola espera es MEDIA y cola actual es BAJA → urgencia MEDIA
        rules.append(min(fq_w["medium"], fq_c["low"]) * 0.6)
        # Si ambas colas son similares y tiempo es LARGO → urgencia MEDIA
        rules.append(min(ft["long"], 1 - abs(q_current - q_waiting) / max(1, q_current + q_waiting)) * 0.5)
        # Timeout: si el tiempo es muy largo → urgencia ALTA
        timeout_urgency = max(0.0, (duration - config.MAX_GREEN * 0.8) / (config.MAX_GREEN * 0.2))
        rules.append(timeout_urgency)

        urgency = max(rules) if rules else 0.0
        return self._defuzzify(urgency)


# ══════════════════════════════════════════════════════════════════════════════
# BASELINE HUMANO
# ══════════════════════════════════════════════════════════════════════════════

class BaselineHumano(BaseController):
    """
    Imita la heurística de un operador humano:
    Cambia la fase si la cola en rojo supera en un 30% a la cola en verde
    y ya se cumplió el mínimo de verde.
    """

    THRESHOLD = 0.30   # 30% más de cola para cambiar

    def _compute_action(self, state: Dict) -> int:
        phase = state["phase"]
        duration = state["phase_duration"]

        if duration < config.MIN_GREEN:
            return 0
        if duration >= config.MAX_GREEN:
            return 1

        q_green = state["queue_ns"] if phase == 0 else state["queue_ew"]
        q_red   = state["queue_ew"] if phase == 0 else state["queue_ns"]

        if q_red > q_green * (1 + self.THRESHOLD):
            return 1
        return 0


# ══════════════════════════════════════════════════════════════════════════════
# FACTORY
# ══════════════════════════════════════════════════════════════════════════════

CONTROLLER_MAP = {
    "webster":      WebsterController,
    "max_pressure": MaxPressureController,
    "multi_obj":    MultiObjectiveController,
    "fuzzy":        FuzzyController,
    "human":        BaselineHumano,
}

def get_controller(name: str, sumo: SumoInterface) -> BaseController:
    """Retorna una instancia del controlador indicado."""
    cls = CONTROLLER_MAP.get(name.lower())
    if cls is None:
        raise ValueError(f"Controlador desconocido: '{name}'. Opciones: {list(CONTROLLER_MAP.keys())}")
    return cls(sumo)
