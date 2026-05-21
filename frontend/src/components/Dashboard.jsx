import React, { useState, useEffect, useCallback, useRef } from "react";
import {
  LineChart,
  Line,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";
import { api } from "../utils/api.js";
import IntersectionViz from "./IntersectionViz.jsx";

const ALGO_OPTIONS = [
  { value: "webster", label: "Webster" },
  { value: "max_pressure", label: "Max-Pressure" },
  { value: "multi_obj", label: "Multi-Objetivo" },
  { value: "fuzzy", label: "Fuzzy Logic" },
  { value: "human", label: "Baseline Humano" },
  { value: "rl", label: "PPO (RL)" },
];

const FLOW_OPTIONS = [
  { value: "light", label: "Ligero (60%)" },
  { value: "normal", label: "Normal (100%)" },
  { value: "heavy", label: "Alto (120%)" },
];

const DURATION_OPTIONS = [
  { value: 300, label: "5 min" },
  { value: 600, label: "10 min" },
  { value: 1800, label: "30 min" },
  { value: 3600, label: "60 min" },
];

const CustomTooltip = ({ active, payload, label }) => {
  if (!active || !payload?.length) return null;
  return (
    <div
      style={{
        background: "var(--bg-elevated)",
        border: "1px solid var(--border)",
        borderRadius: 6,
        padding: "8px 12px",
        fontSize: "0.72rem",
      }}
    >
      <div style={{ color: "var(--text-muted)", marginBottom: 4 }}>
        Paso {label}
      </div>
      {payload.map((p, i) => (
        <div key={i} style={{ color: p.color }}>
          {p.name}:{" "}
          <strong>
            {typeof p.value === "number" ? p.value.toFixed(1) : p.value}
          </strong>
        </div>
      ))}
    </div>
  );
};

export default function Dashboard({ socket, serverStatus, setLog }) {
  const [algorithm, setAlgorithm] = useState("webster");
  const [flowLevel, setFlowLevel] = useState("normal");
  const [duration, setDuration] = useState(600);
  const [running, setRunning] = useState(false);
  const [currentState, setCurrentState] = useState(null);
  const [chartData, setChartData] = useState([]);
  const [error, setError] = useState(null);

  const addLog = useCallback(
    (msg, type = "info") => {
      setLog((prev) => [
        ...prev.slice(-99),
        {
          time: new Date().toLocaleTimeString("es-CO", {
            hour: "2-digit",
            minute: "2-digit",
            second: "2-digit",
          }),
          msg,
          type,
        },
      ]);
    },
    [setLog],
  );

  useEffect(() => {
    if (!socket) return;
    const off1 = socket.on("sim_step", (data) => {
      setCurrentState(data);
      setChartData((prev) => {
        const next = [
          ...prev,
          {
            step: data.step,
            queue_ns: data.queue_ns,
            queue_ew: data.queue_ew,
            // wait_ns/wait_ew llegan en segundos desde el backend; guardamos en segundos
            // para que coincidan con los KPIs del dashboard
            wait_ns: parseFloat(data.wait_ns.toFixed(1)),
            wait_ew: parseFloat(data.wait_ew.toFixed(1)),
            throughput: data.throughput,
          },
        ];
        return next.slice(-150);
      });
    });
    const off2 = socket.on("sim_started", (d) => {
      setRunning(true);
      setChartData([]);
      addLog(`Simulación iniciada: ${d.algorithm} | ${d.flow_level}`, "ok");
    });
    const off3 = socket.on("sim_finished", (d) => {
      setRunning(false);
      addLog(
        `Simulación completada. Throughput: ${d.total_throughput} veh | Espera prom: ${d.avg_wait_total?.toFixed(1)}s`,
        "ok",
      );
    });
    const off4 = socket.on("sim_error", (d) => {
      setRunning(false);
      setError(d.error);
      addLog(`Error: ${d.error}`, "err");
    });
    return () => {
      off1();
      off2();
      off3();
      off4();
    };
  }, [socket, addLog]);

  const handleStart = async () => {
    try {
      setError(null);
      await api.startSim(algorithm, flowLevel, duration);
    } catch (e) {
      setError(e.message);
      addLog(`Error al iniciar: ${e.message}`, "err");
    }
  };

  const handleStop = async () => {
    try {
      await api.stopSim();
      setRunning(false);
      addLog("Simulación detenida por el usuario");
    } catch (e) {
      addLog(`Error al detener: ${e.message}`, "err");
    }
  };

  const phase = currentState?.phase ?? 0;
  const qNS = currentState?.queue_ns ?? 0;
  const qEW = currentState?.queue_ew ?? 0;
  const wNS = currentState?.wait_ns ?? 0;
  const wEW = currentState?.wait_ew ?? 0;
  const phaseTime = currentState?.phase_duration ?? 0;
  const step = currentState?.step ?? 0;
  // total_throughput: vehículos acumulados que salieron de la intersección
  const throughput = currentState?.total_throughput ?? 0;
  // throughput por paso: vehículos que cruzaron en el último paso
  const stepThroughput = currentState?.throughput ?? 0;
  // vehículos activos en escena
  const vehicleCount = currentState?.vehicle_count ?? 0;
  const progress = currentState?.progress ?? 0;

  return (
    <div className="fade-in">
      <div className="section-title">Dashboard</div>

      <div className="grid-sidebar" style={{ marginBottom: 20 }}>
        {/* Control Panel */}
        <div className="card">
          <div className="card-header">
            <span className="card-title">Control</span>
            {running && (
              <span className="status-pill active">
                <span className="status-dot" />
                LIVE
              </span>
            )}
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <div className="select-group">
              <label className="select-label">Algoritmo</label>
              <select
                className="select-field"
                value={algorithm}
                onChange={(e) => setAlgorithm(e.target.value)}
                disabled={running}
              >
                {ALGO_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="select-group">
              <label className="select-label">Nivel de Tráfico</label>
              <select
                className="select-field"
                value={flowLevel}
                onChange={(e) => setFlowLevel(e.target.value)}
                disabled={running}
              >
                {FLOW_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="select-group">
              <label className="select-label">Duración</label>
              <select
                className="select-field"
                value={duration}
                onChange={(e) => setDuration(Number(e.target.value))}
                disabled={running}
              >
                {DURATION_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </div>

            {error && (
              <div
                style={{
                  background: "var(--red-dim)",
                  border: "1px solid var(--red-signal)",
                  borderRadius: 6,
                  padding: "8px 12px",
                  fontSize: "0.72rem",
                  color: "var(--red-signal)",
                }}
              >
                {error}
              </div>
            )}

            <div style={{ display: "flex", gap: 8 }}>
              <button
                className="btn btn-primary"
                onClick={handleStart}
                disabled={running || !serverStatus.connected}
                style={{ flex: 1 }}
              >
                ▶ Iniciar
              </button>
              <button
                className="btn btn-danger"
                onClick={handleStop}
                disabled={!running}
              >
                ■ Stop
              </button>
            </div>

            {/* Progress */}
            {running && (
              <div>
                <div
                  style={{
                    fontSize: "0.65rem",
                    color: "var(--text-muted)",
                    marginBottom: 4,
                  }}
                >
                  PROGRESO — Paso {step}
                </div>
                <div className="progress-bar">
                  <div
                    className="progress-fill"
                    style={{ width: `${progress * 100}%` }}
                  />
                </div>
              </div>
            )}
          </div>

          {/* Intersection visualizer */}
          <div
            style={{ marginTop: 20, display: "flex", justifyContent: "center" }}
          >
            <IntersectionViz
              phase={phase}
              queueNS={qNS}
              queueEW={qEW}
              phaseTime={phaseTime}
            />
          </div>
        </div>

        {/* Right: metrics + charts */}
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          {/* KPIs */}
          <div className="metrics-grid">
            <div className="metric-card green">
              <div className="metric-label">Cola NS</div>
              <div className="metric-value">{Math.round(qNS)}</div>
              <div className="metric-unit">vehículos</div>
            </div>
            <div className="metric-card red">
              <div className="metric-label">Cola EW</div>
              <div className="metric-value">{Math.round(qEW)}</div>
              <div className="metric-unit">vehículos</div>
            </div>
            <div className="metric-card amber">
              <div className="metric-label">Espera NS</div>
              <div className="metric-value">{wNS.toFixed(0)}</div>
              <div className="metric-unit">seg (carriles)</div>
            </div>
            <div className="metric-card blue">
              <div className="metric-label">Espera EW</div>
              <div className="metric-value">{wEW.toFixed(0)}</div>
              <div className="metric-unit">seg (carriles)</div>
            </div>
            <div className="metric-card violet">
              <div className="metric-label">Throughput acum.</div>
              <div className="metric-value">{throughput}</div>
              <div className="metric-unit">veh. totales</div>
            </div>
            <div
              className="metric-card"
              style={{ borderColor: "var(--border)" }}
            >
              <div className="metric-label">En escena</div>
              <div className="metric-value">{vehicleCount}</div>
              <div className="metric-unit">veh. activos</div>
            </div>
          </div>

          {/* Queue chart */}
          <div className="card">
            <div className="card-header">
              <span className="card-title">Colas en Tiempo Real</span>
            </div>
            <div className="chart-wrapper">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart
                  data={chartData}
                  margin={{ top: 4, right: 8, left: -20, bottom: 0 }}
                >
                  <defs>
                    <linearGradient id="gradNS" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#22c55e" stopOpacity={0.3} />
                      <stop offset="95%" stopColor="#22c55e" stopOpacity={0} />
                    </linearGradient>
                    <linearGradient id="gradEW" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#ef4444" stopOpacity={0.3} />
                      <stop offset="95%" stopColor="#ef4444" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid
                    strokeDasharray="3 3"
                    stroke="var(--border)"
                    vertical={false}
                  />
                  <XAxis
                    dataKey="step"
                    tick={{ fontSize: 9 }}
                    stroke="var(--border)"
                  />
                  <YAxis tick={{ fontSize: 9 }} stroke="var(--border)" />
                  <Tooltip content={<CustomTooltip />} />
                  <Legend wrapperStyle={{ fontSize: "0.7rem" }} />
                  <Area
                    type="monotone"
                    dataKey="queue_ns"
                    name="Cola NS"
                    stroke="#22c55e"
                    fill="url(#gradNS)"
                    strokeWidth={2}
                    dot={false}
                  />
                  <Area
                    type="monotone"
                    dataKey="queue_ew"
                    name="Cola EW"
                    stroke="#ef4444"
                    fill="url(#gradEW)"
                    strokeWidth={2}
                    dot={false}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Waiting time chart */}
          <div className="card">
            <div className="card-header">
              <span className="card-title">
                Tiempo de Espera por Paso (seg)
              </span>
            </div>
            <div className="chart-wrapper">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart
                  data={chartData}
                  margin={{ top: 4, right: 8, left: -20, bottom: 0 }}
                >
                  <CartesianGrid
                    strokeDasharray="3 3"
                    stroke="var(--border)"
                    vertical={false}
                  />
                  <XAxis
                    dataKey="step"
                    tick={{ fontSize: 9 }}
                    stroke="var(--border)"
                  />
                  <YAxis tick={{ fontSize: 9 }} stroke="var(--border)" />
                  <Tooltip content={<CustomTooltip />} />
                  <Legend wrapperStyle={{ fontSize: "0.7rem" }} />
                  <Line
                    type="monotone"
                    dataKey="wait_ns"
                    name="Espera NS (s)"
                    stroke="#f59e0b"
                    strokeWidth={2}
                    dot={false}
                  />
                  <Line
                    type="monotone"
                    dataKey="wait_ew"
                    name="Espera EW (s)"
                    stroke="#38bdf8"
                    strokeWidth={2}
                    dot={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
