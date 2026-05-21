import React, { useState, useEffect, useCallback } from 'react'
import {
  LineChart, Line, AreaChart, Area,
  XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer,
  ReferenceLine,
} from 'recharts'
import { api } from '../utils/api.js'

const CURRICULUM_COLORS = ['#38bdf8', '#f59e0b', '#ef4444']

const CustomTooltip = ({ active, payload, label }) => {
  if (!active || !payload?.length) return null
  return (
    <div style={{
      background: 'var(--bg-elevated)', border: '1px solid var(--border)',
      borderRadius: 6, padding: '8px 12px', fontSize: '0.72rem',
    }}>
      <div style={{ color: 'var(--text-muted)', marginBottom: 4 }}>Ep {label}</div>
      {payload.map((p, i) => (
        <div key={i} style={{ color: p.color }}>
          {p.name}: <strong>{typeof p.value === 'number' ? p.value.toFixed(3) : p.value}</strong>
        </div>
      ))}
    </div>
  )
}

export default function RLPanel({ socket, setLog }) {
  const [training, setTraining] = useState(false)
  const [trained, setTrained] = useState(false)
  const [episodes, setEpisodes] = useState([])
  const [currentPhase, setCurrentPhase] = useState(null)
  const [totalEps, setTotalEps] = useState(0)
  const [curriculum, setCurriculum] = useState([])
  const [smoothed, setSmoothed] = useState([])

  const addLog = useCallback((msg, type = 'info') => {
    setLog(prev => [...prev.slice(-99), {
      time: new Date().toLocaleTimeString('es-CO', { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
      msg, type
    }])
  }, [setLog])

  // Load curriculum info
  useEffect(() => {
    api.curriculum().then(d => setCurriculum(d.curriculum)).catch(() => {})
    api.rlStatus().then(d => {
      setTraining(d.training)
      setTrained(d.trained)
      if (d.recent_metrics?.length) {
        setEpisodes(d.recent_metrics)
        setTotalEps(d.total_episodes)
      }
    }).catch(() => {})
  }, [])

  // Socket events
  useEffect(() => {
    if (!socket) return

    const off1 = socket.on('training_phase', (d) => {
      setCurrentPhase(d)
      addLog(`▶ ${d.name} — ${d.episodes} episodios (×${d.multiplier})`, 'ok')
    })

    const off2 = socket.on('training_episode', (d) => {
      setTraining(true)
      setTotalEps(d.total_episodes)
      setEpisodes(prev => {
        const next = [...prev, d]
        return next.slice(-300)
      })
    })

    const off3 = socket.on('training_complete', (d) => {
      setTraining(false)
      setTrained(true)
      setCurrentPhase(null)
      addLog(`✓ Entrenamiento completado — ${d.total_episodes} episodios totales`, 'ok')
    })

    const off4 = socket.on('training_error', (d) => {
      setTraining(false)
      addLog(`✗ Error en entrenamiento: ${d.error}`, 'err')
    })

    return () => { off1(); off2(); off3(); off4() }
  }, [socket, addLog])

  // Compute smoothed rewards (rolling avg 10)
  useEffect(() => {
    if (episodes.length < 2) { setSmoothed(episodes); return }
    const window = 10
    const s = episodes.map((ep, i) => {
      const slice = episodes.slice(Math.max(0, i - window + 1), i + 1)
      const avg = slice.reduce((a, b) => a + (b.reward || 0), 0) / slice.length
      return { ...ep, reward_smooth: parseFloat(avg.toFixed(3)) }
    })
    setSmoothed(s)
  }, [episodes])

  const handleStartTraining = async () => {
    try {
      await api.startTraining()
      setTraining(true)
      setEpisodes([])
      setTotalEps(0)
      addLog('Entrenamiento PPO iniciado (curricular: 3 fases)', 'ok')
    } catch (e) {
      addLog(`Error: ${e.message}`, 'err')
    }
  }

  const handleStopTraining = async () => {
    try {
      await api.stopTraining()
      addLog('Detención solicitada...')
    } catch (e) {
      addLog(`Error: ${e.message}`, 'err')
    }
  }

  // Identify phase boundaries
  const phaseBoundaries = []
  let lastPhase = null
  smoothed.forEach((ep, i) => {
    if (ep.curriculum_phase !== lastPhase) {
      phaseBoundaries.push({ episode: ep.total_episodes, phase: ep.curriculum_phase })
      lastPhase = ep.curriculum_phase
    }
  })

  const totalCurriculumEps = curriculum.reduce((a, p) => a + p.episodes, 0)
  const progressPct = totalCurriculumEps > 0
    ? Math.min(100, (totalEps / totalCurriculumEps) * 100).toFixed(1)
    : 0

  return (
    <div className="fade-in">
      <div className="section-title">Entrenamiento RL — PPO</div>

      <div className="grid-sidebar" style={{ marginBottom: 20 }}>
        {/* Left: control */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          {/* Status card */}
          <div className="card">
            <div className="card-header">
              <span className="card-title">Estado</span>
              {training && (
                <span className="status-pill active">
                  <span className="status-dot"/>Entrenando
                </span>
              )}
              {trained && !training && (
                <span className="status-pill" style={{ borderColor: 'var(--green-signal)', color: 'var(--green-signal)' }}>
                  ✓ Entrenado
                </span>
              )}
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div className="metrics-grid" style={{ gridTemplateColumns: '1fr 1fr' }}>
                <div className="metric-card amber">
                  <div className="metric-label">Episodios</div>
                  <div className="metric-value" style={{ fontSize: '1.4rem' }}>{totalEps}</div>
                  <div className="metric-unit">de {totalCurriculumEps}</div>
                </div>
                <div className="metric-card blue">
                  <div className="metric-label">Progreso</div>
                  <div className="metric-value" style={{ fontSize: '1.4rem' }}>{progressPct}%</div>
                  <div className="metric-unit">completado</div>
                </div>
              </div>

              {training && (
                <div>
                  <div className="progress-bar">
                    <div className="progress-fill" style={{ width: `${progressPct}%` }}/>
                  </div>
                </div>
              )}

              {currentPhase && (
                <div className={`phase-badge phase-${currentPhase.phase}`}>
                  <span>Fase {currentPhase.phase}</span>
                  <span>{currentPhase.name}</span>
                </div>
              )}

              <div style={{ display: 'flex', gap: 8 }}>
                <button
                  className="btn btn-primary"
                  onClick={handleStartTraining}
                  disabled={training}
                  style={{ flex: 1 }}
                >
                  ▶ Entrenar
                </button>
                <button
                  className="btn btn-danger"
                  onClick={handleStopTraining}
                  disabled={!training}
                >
                  ■ Stop
                </button>
              </div>
            </div>
          </div>

          {/* Curriculum plan */}
          <div className="card">
            <div className="card-header">
              <span className="card-title">Curriculum</span>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {curriculum.map((phase, i) => {
                const done = totalEps >= curriculum.slice(0, i + 1).reduce((a, p) => a + p.episodes, 0)
                const active = currentPhase?.phase === i + 1
                return (
                  <div
                    key={i}
                    style={{
                      display: 'flex', alignItems: 'center', gap: 10,
                      padding: '8px 12px',
                      borderRadius: 6,
                      background: active ? 'var(--bg-elevated)' : 'transparent',
                      border: `1px solid ${active ? CURRICULUM_COLORS[i] : 'var(--border)'}`,
                    }}
                  >
                    <span style={{ color: CURRICULUM_COLORS[i], fontSize: '1rem' }}>
                      {done ? '✓' : active ? '▶' : '○'}
                    </span>
                    <div style={{ flex: 1 }}>
                      <div style={{ fontSize: '0.78rem', color: active ? 'var(--text-primary)' : 'var(--text-secondary)' }}>
                        {phase.name}
                      </div>
                      <div style={{ fontSize: '0.65rem', color: 'var(--text-muted)' }}>
                        ×{phase.multiplier} flujo · {phase.episodes} episodios
                      </div>
                    </div>
                  </div>
                )
              })}
            </div>
          </div>

          {/* Last episode stats */}
          {episodes.length > 0 && (
            <div className="card">
              <div className="card-header"><span className="card-title">Último Episodio</span></div>
              {(() => {
                const last = episodes[episodes.length - 1]
                return (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 6, fontSize: '0.78rem' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                      <span style={{ color: 'var(--text-muted)' }}>Reward</span>
                      <span style={{ color: last.reward >= 0 ? 'var(--green-signal)' : 'var(--red-signal)', fontWeight: 700 }}>
                        {last.reward?.toFixed(2)}
                      </span>
                    </div>
                    <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                      <span style={{ color: 'var(--text-muted)' }}>Throughput</span>
                      <span style={{ color: 'var(--blue-data)' }}>{last.throughput} veh</span>
                    </div>
                    <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                      <span style={{ color: 'var(--text-muted)' }}>Cambios de fase</span>
                      <span style={{ color: 'var(--amber)' }}>{last.phase_changes}</span>
                    </div>
                  </div>
                )
              })()}
            </div>
          )}
        </div>

        {/* Right: reward chart */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div className="card" style={{ flex: 1 }}>
            <div className="card-header">
              <span className="card-title">Curva de Recompensa</span>
              <span style={{ fontSize: '0.65rem', color: 'var(--text-muted)' }}>
                Media móvil 10 eps
              </span>
            </div>
            <div className="chart-wrapper-tall">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={smoothed} margin={{ top: 4, right: 8, left: -10, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false}/>
                  <XAxis dataKey="total_episodes" tick={{ fontSize: 9 }} stroke="var(--border)"/>
                  <YAxis tick={{ fontSize: 9 }} stroke="var(--border)"/>
                  <Tooltip content={<CustomTooltip/>}/>
                  <ReferenceLine y={0} stroke="var(--border-bright)" strokeDasharray="4 2"/>
                  {phaseBoundaries.slice(1).map((b, i) => (
                    <ReferenceLine
                      key={i}
                      x={b.episode}
                      stroke={CURRICULUM_COLORS[b.phase - 1]}
                      strokeDasharray="4 4"
                      label={{ value: `F${b.phase}`, position: 'top', fill: CURRICULUM_COLORS[b.phase - 1], fontSize: 9 }}
                    />
                  ))}
                  <Line
                    type="monotone" dataKey="reward" name="Reward"
                    stroke="var(--border-bright)" strokeWidth={1} dot={false} opacity={0.4}
                  />
                  <Line
                    type="monotone" dataKey="reward_smooth" name="Media móvil"
                    stroke="var(--amber)" strokeWidth={2} dot={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="card">
            <div className="card-header">
              <span className="card-title">Throughput por Episodio</span>
            </div>
            <div className="chart-wrapper">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={smoothed} margin={{ top: 4, right: 8, left: -10, bottom: 0 }}>
                  <defs>
                    <linearGradient id="gradTP" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#38bdf8" stopOpacity={0.3}/>
                      <stop offset="95%" stopColor="#38bdf8" stopOpacity={0}/>
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false}/>
                  <XAxis dataKey="total_episodes" tick={{ fontSize: 9 }} stroke="var(--border)"/>
                  <YAxis tick={{ fontSize: 9 }} stroke="var(--border)"/>
                  <Tooltip content={<CustomTooltip/>}/>
                  <Area type="monotone" dataKey="throughput" name="Throughput"
                    stroke="#38bdf8" fill="url(#gradTP)" strokeWidth={2} dot={false}/>
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
