const BASE = '/api'

async function apiFetch(path, options = {}) {
  const res = await fetch(BASE + path, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error(err.error || 'API error')
  }
  return res.json()
}

export const api = {
  health: ()                         => apiFetch('/health'),
  algorithms: ()                     => apiFetch('/algorithms'),
  config: ()                         => apiFetch('/config'),

  startSim: (algorithm, flow_level, duration) =>
    apiFetch('/simulation/start', {
      method: 'POST',
      body: JSON.stringify({ algorithm, flow_level, duration }),
    }),

  stopSim: ()  => apiFetch('/simulation/stop', { method: 'POST' }),
  simStatus: () => apiFetch('/simulation/status'),

  startTraining: () => apiFetch('/rl/train', { method: 'POST' }),
  stopTraining: ()  => apiFetch('/rl/stop_training', { method: 'POST' }),
  rlStatus: ()      => apiFetch('/rl/status'),
  curriculum: ()    => apiFetch('/rl/curriculum'),

  startCompare: (algorithms, flow_level, duration) =>
    apiFetch('/compare', {
      method: 'POST',
      body: JSON.stringify({ algorithms, flow_level, duration }),
    }),

  compareResults: () => apiFetch('/compare/results'),
}
