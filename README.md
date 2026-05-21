# 🚦 Neural Flow Baq

**Sistema Inteligente de Control de Semáforos con PPO**
Barranquilla, Colombia · Python + SUMO + stable-baselines3 + React

---

## ¿Qué es?

Neural Flow Baq es un sistema de control adaptativo de semáforos para una intersección de dos vías (Norte-Sur y Este-Oeste). Combina simulación de tráfico microscópica (SUMO) con aprendizaje por refuerzo (PPO) y permite comparar 6 estrategias de control en tiempo real desde un dashboard web.

---

## Requisitos

| Herramienta | Versión mínima | Notas            |
| ----------- | -------------- | ---------------- |
| Python      | 3.10+          |                  |
| SUMO        | 1.16+          | Con TraCI        |
| Node.js     | 18+            | Para el frontend |
| pip         | 23+            |                  |

---

## Instalación

### 1. Clonar / descomprimir el proyecto

```bash
cd neural-flow-baq
```

### 2. Configurar SUMO_HOME

**Linux/Mac** — Agrega esto a tu `~/.bashrc` o `~/.zshrc`:

```bash
export SUMO_HOME="/usr/share/sumo"        # Debian/Ubuntu
# export SUMO_HOME="/opt/homebrew/opt/sumo"  # macOS Homebrew
export PYTHONPATH="$SUMO_HOME/tools:$PYTHONPATH"
```

**Windows** — Variable de entorno del sistema:

```
SUMO_HOME = C:\Program Files (x86)\Eclipse\Sumo
```

### 3. Backend Python

```bash
cd backend
python -m venv venv

# Linux/Mac
source venv/bin/activate

# Windows
venv\Scripts\activate

pip install -r requirements.txt
```

### 4. Frontend React

```bash
cd ../frontend
npm install
```

---

## Uso

### Arranque rápido (dos terminales)

**Terminal 1 — Backend:**

```bash
cd backend
Set-ExecutionPolicy -ExecutionPolicy Bypass -Scope Process
source venv/bin/activate   # o venv\Scripts\activate en Windows
python api.py
```

El servidor arranca en `http://localhost:5000`

**Terminal 2 — Frontend:**

```bash
cd frontend
npm run dev
```

Abre `http://localhost:3000` en tu navegador.

---

### Script de arranque automático (Linux/Mac)

```bash
chmod +x start.sh
./start.sh
```

---

## Flujo de uso

1. **Dashboard** → Selecciona un algoritmo clásico (Webster, Max-Pressure, Fuzzy...) y lanza la simulación. Verás las colas y tiempos de espera actualizándose en tiempo real.

2. **RL / PPO** → Inicia el entrenamiento PPO. El agente aprende en 3 fases curriculares:
   - Fase 1: Tráfico ligero (60%) — 150 episodios
   - Fase 2: Tráfico normal (100%) — 250 episodios
   - Fase 3: Tráfico alto (120%) — 200 episodios
     La curva de recompensa se actualiza episodio a episodio.

3. **Comparar** → Ejecuta múltiples algoritmos secuencialmente y compara sus métricas con gráficas de barras y radar.

---

## Estructura del Proyecto

```
neural-flow-baq/
├── backend/
│   ├── api.py              ← Servidor Flask + SocketIO
│   ├── main.py             ← Motor de simulación y comparador
│   ├── config.py           ← Configuración central
│   ├── sumo_interface.py   ← Interfaz TraCI con SUMO
│   ├── ppo_manager.py      ← Entorno Gymnasium + Gestor PPO
│   ├── requirements.txt
│   ├── controllers/
│   │   └── controllers.py  ← Webster, Max-Pressure, Fuzzy, etc.
│   ├── sumo_config/
│   │   ├── intersection.net.xml
│   │   ├── routes.rou.xml
│   │   └── intersection.sumocfg
│   ├── models/             ← Modelos PPO entrenados (auto-generado)
│   └── results/            ← CSVs de simulación (auto-generado)
│
├── frontend/
│   ├── src/
│   │   ├── App.jsx
│   │   ├── index.css
│   │   ├── components/
│   │   │   ├── Dashboard.jsx
│   │   │   ├── RLPanel.jsx
│   │   │   ├── ComparePanel.jsx
│   │   │   └── IntersectionViz.jsx
│   │   ├── hooks/
│   │   │   └── useSocket.js
│   │   └── utils/
│   │       └── api.js
│   ├── package.json
│   └── vite.config.js
│
├── start.sh                ← Script de arranque (Linux/Mac)
└── README.md
```

---

## Algoritmos disponibles

| ID             | Nombre          | Descripción                                                  |
| -------------- | --------------- | ------------------------------------------------------------ |
| `webster`      | Webster         | Ciclo óptimo basado en flujos de saturación                  |
| `max_pressure` | Max-Pressure    | Prioriza la dirección con mayor presión de cola              |
| `multi_obj`    | Multi-Objetivo  | Combina cola, espera y tasa de llegada ponderadas            |
| `fuzzy`        | Fuzzy Logic     | Reglas lingüísticas difusas (Mamdani)                        |
| `human`        | Baseline Humano | Heurística de operador: cambia si cola roja > 30% cola verde |
| `rl`           | PPO (RL)        | Agente entrenado con Proximal Policy Optimization            |

---

## API REST

| Método | Endpoint                | Descripción                         |
| ------ | ----------------------- | ----------------------------------- |
| GET    | `/api/health`           | Estado del servidor                 |
| GET    | `/api/algorithms`       | Lista de algoritmos disponibles     |
| POST   | `/api/simulation/start` | Iniciar simulación                  |
| POST   | `/api/simulation/stop`  | Detener simulación                  |
| POST   | `/api/rl/train`         | Iniciar entrenamiento PPO           |
| POST   | `/api/rl/stop_training` | Detener entrenamiento               |
| GET    | `/api/rl/status`        | Estado del entrenamiento y métricas |
| POST   | `/api/compare`          | Iniciar comparación de algoritmos   |
| GET    | `/api/compare/results`  | Resultados de la última comparación |

### Ejemplo: iniciar simulación con cURL

```bash
curl -X POST http://localhost:5000/api/simulation/start \
  -H "Content-Type: application/json" \
  -d '{"algorithm": "fuzzy", "flow_level": "normal", "duration": 600}'
```

---

## Eventos SocketIO (tiempo real)

| Evento              | Dirección       | Descripción                            |
| ------------------- | --------------- | -------------------------------------- |
| `sim_step`          | server → client | Estado de la intersección cada 5 pasos |
| `sim_started`       | server → client | Simulación iniciada                    |
| `sim_finished`      | server → client | Resumen final                          |
| `training_episode`  | server → client | Métricas por episodio                  |
| `training_phase`    | server → client | Cambio de fase curricular              |
| `training_complete` | server → client | Entrenamiento completado               |
| `compare_result`    | server → client | Resultado de un algoritmo              |
| `compare_finished`  | server → client | Todos los resultados                   |

---

## Solución de problemas

**TraCI no se puede importar:**

```bash
# Verificar SUMO_HOME
echo $SUMO_HOME
ls $SUMO_HOME/tools/traci

# Agregar manualmente a PYTHONPATH
export PYTHONPATH="/usr/share/sumo/tools:$PYTHONPATH"
```

**Puerto 5000 en uso:**

```bash
# Cambiar en backend/config.py
SERVER_PORT = 5001
```

**Error "No se pudo conectar a SUMO":**

- Verifica que el binario `sumo` esté en el PATH: `which sumo`
- Verifica que SUMO_HOME esté correctamente configurado

---

## Tecnologías

- **Backend:** Python 3, Flask, Flask-SocketIO, stable-baselines3, Gymnasium, SUMO + TraCI
- **Frontend:** React 18, Vite, Recharts, Socket.IO client
- **RL:** PPO (Proximal Policy Optimization) con aprendizaje curricular

---

_Desarrollado para Barranquilla — Neural Flow Baq_
