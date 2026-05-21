"""
Neural Flow Baq - Configuración Central
Sistema de control adaptativo de semáforos con PPO
"""

import os
import torch

# ─── RUTAS DEL PROYECTO ────────────────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SUMO_CONFIG_DIR = os.path.join(BASE_DIR, "sumo_config")
RESULTS_DIR = os.path.join(BASE_DIR, "results")
MODELS_DIR = os.path.join(BASE_DIR, "models")

os.makedirs(RESULTS_DIR, exist_ok=True)
os.makedirs(MODELS_DIR, exist_ok=True)

# ─── CONFIGURACIÓN SUMO ────────────────────────────────────────────────────────
SUMO_CFG = os.path.join(SUMO_CONFIG_DIR, "intersection.sumocfg")
SUMO_NET = os.path.join(SUMO_CONFIG_DIR, "intersection.net.xml")
SUMO_ROUTES = os.path.join(SUMO_CONFIG_DIR, "routes.rou.xml")

# Detectar binario SUMO automáticamente (Windows y Linux/Mac)
import platform
_IS_WINDOWS = platform.system() == "Windows"
_EXE = ".exe" if _IS_WINDOWS else ""

SUMO_HOME = os.environ.get(
    "SUMO_HOME",
    r"C:\Program Files (x86)\Eclipse\Sumo" if _IS_WINDOWS else "/usr/share/sumo"
)
SUMO_BINARY     = os.path.join(SUMO_HOME, "bin", f"sumo{_EXE}")
SUMO_GUI_BINARY = os.path.join(SUMO_HOME, "bin", f"sumo-gui{_EXE}")

# Si no existe en SUMO_HOME, intentar en PATH
if not os.path.exists(SUMO_BINARY):
    SUMO_BINARY = f"sumo{_EXE}"

# ─── PARÁMETROS DE SIMULACIÓN ─────────────────────────────────────────────────
SIM_STEP_LENGTH = 1          # segundos por paso
SIM_DURATION = 3600          # duración total en segundos
SIM_PORT_BASE = 8813         # puerto base TraCI

# Carriles de la intersección
NS_LANES = ["NS_0", "NS_1", "NS_2", "SN_0", "SN_1", "SN_2"]
EW_LANES = ["EW_0", "EW_1", "EW_2", "WE_0", "WE_1", "WE_2"]
ALL_LANES = NS_LANES + EW_LANES

# ID del semáforo en SUMO
TRAFFIC_LIGHT_ID = "C"

# Fases del semáforo (índices en SUMO)
PHASE_NS_GREEN = 0    # Verde NS, Rojo EW
PHASE_NS_YELLOW = 1   # Amarillo NS
PHASE_EW_GREEN = 2    # Verde EW, Rojo NS
PHASE_EW_YELLOW = 3   # Amarillo EW

# Tiempos mínimos y máximos de verde (segundos)
MIN_GREEN = 10
MAX_GREEN = 60
YELLOW_TIME = 3

# ─── PARÁMETROS DE FLUJO (vehículos/hora base) ────────────────────────────────
BASE_FLOW = {
    "NS_car": 300,
    "SN_car": 280,
    "EW_car": 250,
    "WE_car": 260,
    "NS_truck": 40,
    "SN_truck": 35,
    "EW_truck": 30,
    "WE_truck": 32,
}

# Multiplicadores por nivel de tráfico
FLOW_MULTIPLIERS = {
    "light":  0.60,
    "normal": 1.00,
    "heavy":  1.20,
}

# ─── CONFIGURACIÓN PPO ────────────────────────────────────────────────────────
_DEVICE = "cuda" if torch.cuda.is_available() else "cpu"

PPO_CONFIG = {
    "learning_rate": 3e-4,
    "n_steps": 2048,
    "batch_size": 64,
    "n_epochs": 10,
    "gamma": 0.99,
    "gae_lambda": 0.95,
    "clip_range": 0.2,
    "ent_coef": 0.01,
    "vf_coef": 0.5,
    "max_grad_norm": 0.5,
    "device": _DEVICE,
}

# Entrenamiento curricular
CURRICULUM = [
    {"name": "Fase 1 - Tráfico Ligero",  "multiplier": 0.60, "episodes": 150},
    {"name": "Fase 2 - Tráfico Normal",  "multiplier": 1.00, "episodes": 250},
    {"name": "Fase 3 - Tráfico Alto",    "multiplier": 1.20, "episodes": 200},
]

TOTAL_EPISODES = sum(p["episodes"] for p in CURRICULUM)
STEPS_PER_EPISODE = 900   # 15 minutos simulados por episodio

# Guardar checkpoint del modelo cada N episodios (0 = desactivado)
CHECKPOINT_EVERY_EPISODES = 50

# ─── PARÁMETROS DE RECOMPENSA ─────────────────────────────────────────────────
REWARD_WEIGHTS = {
    "wait_penalty": 1.0,
    "imbalance_penalty": 0.3,
    "improvement_bonus": 0.5,
}
MAX_EXPECTED_WAIT = 200.0   # segundos, para normalizar

# ─── PARÁMETROS DE CONTROLADORES CLÁSICOS ────────────────────────────────────
WEBSTER_LOST_TIME = 4       # tiempo perdido por ciclo (segundos)
WEBSTER_SATURATION_FLOW = 1800  # veh/hora de luz verde

MAX_PRESSURE_CYCLE = 60     # duración máxima de ciclo en segundos

MULTI_OBJ_WEIGHTS = {
    "queue": 0.5,
    "wait": 0.3,
    "arrival_rate": 0.2,
}

FUZZY_THRESHOLD_LOW = 5
FUZZY_THRESHOLD_HIGH = 20

# ─── CONFIGURACIÓN DEL SERVIDOR ───────────────────────────────────────────────
SERVER_HOST = "0.0.0.0"
SERVER_PORT = 5000
DEBUG_MODE = False

# ─── CONFIGURACIÓN DE EXPORTACIÓN ────────────────────────────────────────────
EXPORT_INTERVAL = 100       # guardar CSV cada N pasos