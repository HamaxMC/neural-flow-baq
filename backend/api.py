"""
Neural Flow Baq - API Flask + SocketIO
Servidor web que expone la simulación al frontend React.
"""

import logging
import os
import sys

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

from flask import Flask, jsonify, request
from flask_socketio import SocketIO
from flask_cors import CORS

import config
from main import SimulationRunner, AlgorithmComparer
from ppo_manager import GestorPPO
from controllers.controllers import CONTROLLER_MAP

# ─── APP ──────────────────────────────────────────────────────────────────────
app = Flask(__name__)
app.config["SECRET_KEY"] = "neural-flow-baq-secret-2024"

CORS(app, origins=["http://localhost:3000", "http://127.0.0.1:3000"])
socketio = SocketIO(
    app,
    cors_allowed_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    async_mode="threading",
)

# ─── SERVICIOS GLOBALES ───────────────────────────────────────────────────────
gestor_ppo = GestorPPO(socketio=socketio)
runner = SimulationRunner(socketio=socketio, gestor_ppo=gestor_ppo)
comparer = AlgorithmComparer(socketio=socketio, gestor_ppo=gestor_ppo)


# ══════════════════════════════════════════════════════════════════════════════
# RUTAS REST
# ══════════════════════════════════════════════════════════════════════════════

@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({
        "status": "ok",
        "simulation_running": runner.is_running,
        "current_algorithm": runner.current_algorithm,
        "training_active": gestor_ppo.is_training,
        "model_trained": gestor_ppo.is_trained,
    })


@app.route("/api/algorithms", methods=["GET"])
def list_algorithms():
    algos = [
        {"id": "webster",      "name": "Webster",        "description": "Fórmula clásica de ciclo óptimo"},
        {"id": "max_pressure", "name": "Max-Pressure",   "description": "Prioriza dirección con mayor presión"},
        {"id": "multi_obj",    "name": "Multi-Objetivo", "description": "Combina cola, espera y llegada"},
        {"id": "fuzzy",        "name": "Fuzzy Logic",    "description": "Control difuso con reglas lingüísticas"},
        {"id": "human",        "name": "Baseline Humano","description": "Heurística de operador humano"},
        {"id": "rl",           "name": "PPO (RL)",       "description": "Agente entrenado con reinforcement learning"},
    ]
    return jsonify({"algorithms": algos})


# ─── CONTROL DE SIMULACIÓN ────────────────────────────────────────────────────

@app.route("/api/simulation/start", methods=["POST"])
def start_simulation():
    data = request.json or {}
    algorithm = data.get("algorithm", "webster")
    flow_level = data.get("flow_level", "normal")
    duration = data.get("duration", config.SIM_DURATION)

    if algorithm not in list(CONTROLLER_MAP.keys()) + ["rl"]:
        return jsonify({"error": f"Algoritmo desconocido: {algorithm}"}), 400

    if algorithm == "rl" and not gestor_ppo.is_trained:
        return jsonify({"error": "El modelo PPO no está entrenado. Entrénalo primero."}), 400

    runner.start(algorithm=algorithm, flow_level=flow_level, duration=duration)
    return jsonify({
        "status": "started",
        "algorithm": algorithm,
        "flow_level": flow_level,
        "duration": duration,
    })


@app.route("/api/simulation/stop", methods=["POST"])
def stop_simulation():
    runner.stop()
    return jsonify({"status": "stopped"})


@app.route("/api/simulation/status", methods=["GET"])
def simulation_status():
    return jsonify({
        "running": runner.is_running,
        "algorithm": runner.current_algorithm,
        "metrics": runner.get_recent_metrics(50),
    })


# ─── ENTRENAMIENTO RL ─────────────────────────────────────────────────────────

@app.route("/api/rl/train", methods=["POST"])
def start_training():
    if gestor_ppo.is_training:
        return jsonify({"error": "Ya hay un entrenamiento en curso"}), 400

    gestor_ppo.start_training()
    return jsonify({
        "status": "training_started",
        "curriculum": config.CURRICULUM,
        "total_episodes": config.TOTAL_EPISODES,
    })


@app.route("/api/rl/stop_training", methods=["POST"])
def stop_training():
    gestor_ppo.stop_training()
    return jsonify({"status": "stop_requested"})


@app.route("/api/rl/status", methods=["GET"])
def rl_status():
    history = gestor_ppo.get_metrics_history()
    recent = history[-50:] if history else []
    return jsonify({
        "training": gestor_ppo.is_training,
        "trained": gestor_ppo.is_trained,
        "total_episodes": len(history),
        "recent_metrics": recent,
    })


@app.route("/api/rl/curriculum", methods=["GET"])
def get_curriculum():
    return jsonify({
        "curriculum": config.CURRICULUM,
        "total_episodes": config.TOTAL_EPISODES,
        "steps_per_episode": config.STEPS_PER_EPISODE,
    })


# ─── COMPARACIÓN ─────────────────────────────────────────────────────────────

@app.route("/api/compare", methods=["POST"])
def start_comparison():
    data = request.json or {}
    algorithms = data.get("algorithms", ["webster", "max_pressure", "fuzzy", "human"])
    flow_level = data.get("flow_level", "normal")
    duration = data.get("duration", 600)

    # Validar
    valid = list(CONTROLLER_MAP.keys()) + ["rl"]
    invalid = [a for a in algorithms if a not in valid]
    if invalid:
        return jsonify({"error": f"Algoritmos inválidos: {invalid}"}), 400

    if comparer.is_running:
        return jsonify({"error": "Ya hay una comparación en curso"}), 400

    comparer.start_comparison(algorithms=algorithms, flow_level=flow_level, duration=duration)
    return jsonify({
        "status": "comparison_started",
        "algorithms": algorithms,
        "flow_level": flow_level,
        "duration": duration,
    })


@app.route("/api/compare/results", methods=["GET"])
def get_comparison_results():
    return jsonify({
        "running": comparer.is_running,
        "results": list(comparer.get_results().values()),
    })


# ─── CONFIGURACIÓN ────────────────────────────────────────────────────────────

@app.route("/api/config", methods=["GET"])
def get_config():
    return jsonify({
        "min_green": config.MIN_GREEN,
        "max_green": config.MAX_GREEN,
        "yellow_time": config.YELLOW_TIME,
        "sim_duration": config.SIM_DURATION,
        "flow_levels": list(config.FLOW_MULTIPLIERS.keys()),
        "curriculum": config.CURRICULUM,
    })


# ══════════════════════════════════════════════════════════════════════════════
# EVENTOS SOCKETIO
# ══════════════════════════════════════════════════════════════════════════════

@socketio.on("connect")
def handle_connect():
    logger.info(f"Cliente conectado: {request.sid}")
    socketio.emit("welcome", {
        "message": "Conectado a Neural Flow Baq",
        "simulation_running": runner.is_running,
        "training_active": gestor_ppo.is_training,
        "model_trained": gestor_ppo.is_trained,
    }, to=request.sid)


@socketio.on("disconnect")
def handle_disconnect():
    logger.info(f"Cliente desconectado: {request.sid}")


@socketio.on("request_status")
def handle_status_request():
    socketio.emit("status_update", {
        "simulation_running": runner.is_running,
        "current_algorithm": runner.current_algorithm,
        "training_active": gestor_ppo.is_training,
        "model_trained": gestor_ppo.is_trained,
        "recent_metrics": runner.get_recent_metrics(20),
    }, to=request.sid)


# ══════════════════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    logger.info("=" * 60)
    logger.info("  Neural Flow Baq — Backend iniciando...")
    logger.info(f"  Puerto: {config.SERVER_PORT}")
    logger.info(f"  SUMO_HOME: {os.environ.get('SUMO_HOME', 'No configurado')}")
    logger.info("=" * 60)

    socketio.run(
        app,
        host=config.SERVER_HOST,
        port=config.SERVER_PORT,
        debug=config.DEBUG_MODE,
        use_reloader=False,
        allow_unsafe_werkzeug=True,
    )
