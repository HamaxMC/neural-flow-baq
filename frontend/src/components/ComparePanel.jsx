import React, { useState, useEffect, useCallback } from "react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
  RadarChart,
  Radar,
  PolarGrid,
  PolarAngleAxis,
  PolarRadiusAxis,
} from "recharts";
import { api } from "../utils/api.js";

const ALGO_LABELS = {
  webster: "Webster",
  max_pressure: "Max-Pressure",
  multi_obj: "Multi-Obj.",
  fuzzy: "Fuzzy Logic",
  human: "Humano",
  rl: "PPO (RL)",
};

const ALGO_COLORS = [
  "#38bdf8",
  "#f59e0b",
  "#22c55e",
  "#a78bfa",
  "#fb923c",
  "#ef4444",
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
      <div style={{ color: "var(--text-muted)", marginBottom: 4 }}>{label}</div>
      {payload.map((p, i) => (
        <div key={i} style={{ color: p.color }}>
          {p.name}:{" "}
          <strong>
            {typeof p.value === "number" ? p.value.toFixed(2) : p.value}
          </strong>
        </div>
      ))}
    </div>
  );
};

export default function ComparePanel({ socket, serverStatus, setLog }) {
  const [selectedAlgos, setSelectedAlgos] = useState([
    "webster",
    "max_pressure",
    "fuzzy",
    "human",
  ]);
  const [flowLevel, setFlowLevel] = useState("normal");
  const [duration, setDuration] = useState(600);
  const [running, setRunning] = useState(false);
  const [results, setResults] = useState([]);
  const [currentAlgo, setCurrentAlgo] = useState(null);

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
    const off1 = socket.on("compare_started", () => {
      setRunning(true);
      setResults([]);
      addLog("Comparación iniciada...", "ok");
    });
    const off2 = socket.on("compare_progress", (d) => {
      setCurrentAlgo(d.current);
      addLog(`Ejecutando: ${ALGO_LABELS[d.current] || d.current}`);
    });
    const off3 = socket.on("compare_result", (d) => {
      setResults((prev) => [...prev, d]);
      addLog(
        `✓ ${ALGO_LABELS[d.algorithm] || d.algorithm} — Espera sum./paso: ${d.avg_wait?.toFixed(1)}s | Throughput: ${d.total_throughput}`,
        "ok",
      );
    });
    const off4 = socket.on("compare_finished", () => {
      setRunning(false);
      setCurrentAlgo(null);
      addLog("Comparación finalizada.", "ok");
    });
    const off5 = socket.on("compare_error", (d) => {
      setRunning(false);
      setCurrentAlgo(null);
      addLog(`Error: ${d.error}`, "err");
    });
    return () => {
      off1();
      off2();
      off3();
      off4();
      off5();
    };
  }, [socket, addLog]);

  const toggleAlgo = (a) => {
    setSelectedAlgos((prev) =>
      prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a],
    );
  };

  const handleStart = async () => {
    if (selectedAlgos.length < 2) {
      addLog("Selecciona al menos 2 algoritmos para comparar.", "err");
      return;
    }
    try {
      await api.startCompare(selectedAlgos, flowLevel, duration);
    } catch (e) {
      addLog(`Error: ${e.message}`, "err");
    }
  };

  // Find best/worst for wait
  const bestWait = results.length
    ? Math.min(...results.map((r) => r.avg_wait))
    : null;
  const worstWait = results.length
    ? Math.max(...results.map((r) => r.avg_wait))
    : null;
  const bestTP = results.length
    ? Math.max(...results.map((r) => r.total_throughput))
    : null;

  // Chart data
  const waitChartData = results.map((r) => ({
    name: ALGO_LABELS[r.algorithm] || r.algorithm,
    "Espera NS": parseFloat(r.avg_wait_ns?.toFixed(2)),
    "Espera EW": parseFloat(r.avg_wait_ew?.toFixed(2)),
  }));

  const tpChartData = results.map((r) => ({
    name: ALGO_LABELS[r.algorithm] || r.algorithm,
    Throughput: r.total_throughput,
    "Veh/min": parseFloat(r.throughput_per_min?.toFixed(1)),
  }));

  // Radar chart: normalize metrics
  const radarData =
    results.length > 0
      ? (() => {
          const maxWait = Math.max(...results.map((r) => r.avg_wait)) || 1;
          const maxTP =
            Math.max(...results.map((r) => r.total_throughput)) || 1;
          const maxPC = Math.max(...results.map((r) => r.phase_changes)) || 1;
          return results.map((r) => ({
            algo: ALGO_LABELS[r.algorithm] || r.algorithm,
            "Bajo espera": parseFloat(
              (100 * (1 - r.avg_wait / maxWait)).toFixed(1),
            ),
            Throughput: parseFloat(
              ((100 * r.total_throughput) / maxTP).toFixed(1),
            ),
            Balance: parseFloat(
              (
                100 *
                (1 -
                  Math.abs(r.avg_wait_ns - r.avg_wait_ew) /
                    Math.max(1, r.avg_wait))
              ).toFixed(1),
            ),
            Estabilidad: parseFloat(
              (100 * (1 - r.phase_changes / maxPC)).toFixed(1),
            ),
          }));
        })()
      : [];

  const allAlgos = Object.keys(ALGO_LABELS);

  return (
    <div className="fade-in">
      <div className="section-title">Comparación de Algoritmos</div>

      <div className="grid-sidebar" style={{ marginBottom: 20 }}>
        {/* Left: config */}
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div className="card">
            <div className="card-header">
              <span className="card-title">Configurar</span>
              {running && (
                <span className="status-pill active">
                  <span className="status-dot" />
                  Corriendo
                </span>
              )}
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              {/* Algorithm selector */}
              <div>
                <div className="select-label" style={{ marginBottom: 8 }}>
                  Algoritmos
                </div>
                <div
                  style={{ display: "flex", flexDirection: "column", gap: 6 }}
                >
                  {allAlgos.map((a) => (
                    <label
                      key={a}
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: 10,
                        padding: "7px 10px",
                        borderRadius: 6,
                        cursor: "pointer",
                        border: `1px solid ${selectedAlgos.includes(a) ? "var(--amber)" : "var(--border)"}`,
                        background: selectedAlgos.includes(a)
                          ? "var(--amber-glow)"
                          : "transparent",
                        transition: "all 0.15s",
                      }}
                    >
                      <input
                        type="checkbox"
                        checked={selectedAlgos.includes(a)}
                        onChange={() => toggleAlgo(a)}
                        disabled={running}
                        style={{ accentColor: "var(--amber)" }}
                      />
                      <span
                        style={{
                          fontSize: "0.8rem",
                          color: selectedAlgos.includes(a)
                            ? "var(--text-primary)"
                            : "var(--text-secondary)",
                        }}
                      >
                        {ALGO_LABELS[a]}
                      </span>
                    </label>
                  ))}
                </div>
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
                <label className="select-label">Duración por algoritmo</label>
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

              {running && currentAlgo && (
                <div
                  style={{
                    padding: "8px 12px",
                    borderRadius: 6,
                    background: "var(--amber-glow)",
                    border: "1px solid var(--amber)",
                    fontSize: "0.75rem",
                    color: "var(--amber)",
                  }}
                >
                  ▶ Ejecutando: {ALGO_LABELS[currentAlgo] || currentAlgo}
                </div>
              )}

              <button
                className="btn btn-primary"
                onClick={handleStart}
                disabled={
                  running || !serverStatus.connected || selectedAlgos.length < 2
                }
              >
                ▶ Comparar
              </button>
            </div>
          </div>

          {/* Results table */}
          {results.length > 0 && (
            <div className="card">
              <div className="card-header">
                <span className="card-title">Tabla de Resultados</span>
              </div>
              <div style={{ overflowX: "auto" }}>
                <table className="compare-table">
                  <thead>
                    <tr>
                      <th>Algoritmo</th>
                      <th>Espera sum. (s/paso)</th>
                      <th>Throughput</th>
                      <th>Cambios fase</th>
                    </tr>
                  </thead>
                  <tbody>
                    {results
                      .slice()
                      .sort((a, b) => a.avg_wait - b.avg_wait)
                      .map((r) => (
                        <tr key={r.algorithm}>
                          <td
                            style={{
                              color: "var(--text-primary)",
                              fontWeight: 600,
                            }}
                          >
                            {ALGO_LABELS[r.algorithm] || r.algorithm}
                          </td>
                          <td
                            className={
                              r.avg_wait === bestWait
                                ? "best"
                                : r.avg_wait === worstWait
                                  ? "worst"
                                  : ""
                            }
                          >
                            {r.avg_wait?.toFixed(1)}
                          </td>
                          <td
                            className={
                              r.total_throughput === bestTP ? "best" : ""
                            }
                          >
                            {r.total_throughput}
                          </td>
                          <td>{r.phase_changes}</td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>

        {/* Right: charts */}
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          {results.length === 0 ? (
            <div
              className="card"
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                minHeight: 300,
              }}
            >
              <div
                style={{
                  textAlign: "center",
                  color: "var(--text-muted)",
                  fontSize: "0.85rem",
                }}
              >
                <div style={{ fontSize: "2rem", marginBottom: 12 }}>📊</div>
                <div>Selecciona algoritmos y ejecuta la comparación</div>
                <div style={{ fontSize: "0.7rem", marginTop: 6 }}>
                  Los resultados aparecerán aquí en tiempo real
                </div>
              </div>
            </div>
          ) : (
            <>
              {/* Waiting time bar chart */}
              <div className="card">
                <div className="card-header">
                  <span className="card-title">
                    Tiempo de Espera por Dirección (s/paso, suma carriles)
                  </span>
                </div>
                <div className="chart-wrapper-tall">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={waitChartData}
                      margin={{ top: 4, right: 8, left: -10, bottom: 0 }}
                    >
                      <CartesianGrid
                        strokeDasharray="3 3"
                        stroke="var(--border)"
                        vertical={false}
                      />
                      <XAxis
                        dataKey="name"
                        tick={{ fontSize: 9 }}
                        stroke="var(--border)"
                      />
                      <YAxis tick={{ fontSize: 9 }} stroke="var(--border)" />
                      <Tooltip content={<CustomTooltip />} />
                      <Legend wrapperStyle={{ fontSize: "0.7rem" }} />
                      <Bar
                        dataKey="Espera NS"
                        fill="#22c55e"
                        radius={[3, 3, 0, 0]}
                      />
                      <Bar
                        dataKey="Espera EW"
                        fill="#ef4444"
                        radius={[3, 3, 0, 0]}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              {/* Throughput bar chart */}
              <div className="card">
                <div className="card-header">
                  <span className="card-title">Throughput Total</span>
                </div>
                <div className="chart-wrapper">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={tpChartData}
                      margin={{ top: 4, right: 8, left: -10, bottom: 0 }}
                    >
                      <CartesianGrid
                        strokeDasharray="3 3"
                        stroke="var(--border)"
                        vertical={false}
                      />
                      <XAxis
                        dataKey="name"
                        tick={{ fontSize: 9 }}
                        stroke="var(--border)"
                      />
                      <YAxis tick={{ fontSize: 9 }} stroke="var(--border)" />
                      <Tooltip content={<CustomTooltip />} />
                      <Legend wrapperStyle={{ fontSize: "0.7rem" }} />
                      <Bar
                        dataKey="Throughput"
                        fill="#38bdf8"
                        radius={[3, 3, 0, 0]}
                      />
                      <Bar
                        dataKey="Veh/min"
                        fill="#a78bfa"
                        radius={[3, 3, 0, 0]}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              {/* Radar chart */}
              {radarData.length > 1 && (
                <div className="card">
                  <div className="card-header">
                    <span className="card-title">
                      Perfil Multi-Métrica (normalizado 0-100)
                    </span>
                  </div>
                  <div style={{ height: 280 }}>
                    <ResponsiveContainer width="100%" height="100%">
                      <RadarChart
                        data={[
                          {
                            metric: "Bajo espera",
                            ...Object.fromEntries(
                              radarData.map((d) => [d.algo, d["Bajo espera"]]),
                            ),
                          },
                          {
                            metric: "Throughput",
                            ...Object.fromEntries(
                              radarData.map((d) => [d.algo, d["Throughput"]]),
                            ),
                          },
                          {
                            metric: "Balance",
                            ...Object.fromEntries(
                              radarData.map((d) => [d.algo, d["Balance"]]),
                            ),
                          },
                          {
                            metric: "Estabilidad",
                            ...Object.fromEntries(
                              radarData.map((d) => [d.algo, d["Estabilidad"]]),
                            ),
                          },
                        ]}
                      >
                        <PolarGrid stroke="var(--border)" />
                        <PolarAngleAxis
                          dataKey="metric"
                          tick={{ fontSize: 10, fill: "var(--text-secondary)" }}
                        />
                        <PolarRadiusAxis
                          angle={30}
                          domain={[0, 100]}
                          tick={{ fontSize: 8, fill: "var(--text-muted)" }}
                        />
                        {radarData.map((d, i) => (
                          <Radar
                            key={d.algo}
                            name={d.algo}
                            dataKey={d.algo}
                            stroke={ALGO_COLORS[i % ALGO_COLORS.length]}
                            fill={ALGO_COLORS[i % ALGO_COLORS.length]}
                            fillOpacity={0.12}
                            strokeWidth={2}
                          />
                        ))}
                        <Legend wrapperStyle={{ fontSize: "0.7rem" }} />
                        <Tooltip />
                      </RadarChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
