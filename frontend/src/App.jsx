import React, { useState, useEffect, useCallback } from 'react'
import { useSocket } from './hooks/useSocket.js'
import { api } from './utils/api.js'
import Dashboard from './components/Dashboard.jsx'
import RLPanel from './components/RLPanel.jsx'
import ComparePanel from './components/ComparePanel.jsx'

const TABS = [
  { id: 'dashboard', label: '⬡ Dashboard' },
  { id: 'rl',        label: '◈ RL / PPO' },
  { id: 'compare',   label: '⊞ Comparar' },
]

export default function App() {
  const [tab, setTab] = useState('dashboard')
  const socket = useSocket()
  const [serverStatus, setServerStatus] = useState({
    connected: false,
    simRunning: false,
    training: false,
    modelTrained: false,
  })
  const [log, setLog] = useState([])

  // Poll server health
  useEffect(() => {
    const check = async () => {
      try {
        const h = await api.health()
        setServerStatus({
          connected: true,
          simRunning: h.simulation_running,
          training: h.training_active,
          modelTrained: h.model_trained,
        })
      } catch {
        setServerStatus(s => ({ ...s, connected: false }))
      }
    }
    check()
    const id = setInterval(check, 5000)
    return () => clearInterval(id)
  }, [])

  // Update status from socket
  useEffect(() => {
    if (!socket) return
    const off = socket.on('status_update', (d) => {
      setServerStatus({
        connected: true,
        simRunning: d.simulation_running,
        training: d.training_active,
        modelTrained: d.model_trained,
      })
    })
    return off
  }, [socket])

  return (
    <div className="app-shell">
      {/* Header */}
      <header className="header">
        <div className="header-brand">
          <div className="brand-icon">🚦</div>
          <div>
            <div className="brand-name">Neural Flow Baq</div>
            <div className="brand-sub">Control Adaptativo · PPO · SUMO</div>
          </div>
        </div>

        <nav className="nav-tabs">
          {TABS.map(t => (
            <button
              key={t.id}
              className={`nav-tab ${tab === t.id ? 'active' : ''}`}
              onClick={() => setTab(t.id)}
            >
              {t.label}
            </button>
          ))}
        </nav>

        <div className="header-status">
          <div className={`status-pill ${socket.connected && serverStatus.connected ? 'active' : ''}`}>
            <span className="status-dot"/>
            {socket.connected && serverStatus.connected ? 'Conectado' : 'Desconectado'}
          </div>
          {serverStatus.simRunning && (
            <div className="status-pill active">
              <span className="status-dot"/>SIM
            </div>
          )}
          {serverStatus.training && (
            <div className="status-pill" style={{ borderColor: 'var(--amber)', color: 'var(--amber)', background: 'var(--amber-glow)' }}>
              <span className="status-dot"/>PPO
            </div>
          )}
          {serverStatus.modelTrained && !serverStatus.training && (
            <div className="status-pill" style={{ borderColor: 'var(--violet)', color: 'var(--violet)', background: 'var(--violet-dim)' }}>
              ✓ Modelo
            </div>
          )}
        </div>
      </header>

      {/* Main */}
      <main className="main-content">
        {/* Tab content */}
        {tab === 'dashboard' && (
          <Dashboard socket={socket} serverStatus={serverStatus} setLog={setLog}/>
        )}
        {tab === 'rl' && (
          <RLPanel socket={socket} setLog={setLog}/>
        )}
        {tab === 'compare' && (
          <ComparePanel socket={socket} serverStatus={serverStatus} setLog={setLog}/>
        )}

        {/* Global log footer */}
        <div className="card" style={{ marginTop: 20 }}>
          <div className="card-header">
            <span className="card-title">Log del Sistema</span>
            <button
              className="btn btn-ghost"
              style={{ padding: '3px 10px', fontSize: '0.65rem' }}
              onClick={() => setLog([])}
            >
              Limpiar
            </button>
          </div>
          <div className="log-panel">
            {log.length === 0 && (
              <div style={{ color: 'var(--text-muted)', fontSize: '0.72rem' }}>
                El log del sistema aparecerá aquí...
              </div>
            )}
            {[...log].reverse().map((entry, i) => (
              <div key={i} className={`log-entry ${entry.type === 'ok' ? 'ok' : entry.type === 'err' ? 'err' : ''}`}>
                <span className="log-time">{entry.time}</span>
                <span className="log-msg">{entry.msg}</span>
              </div>
            ))}
          </div>
        </div>
      </main>
    </div>
  )
}
