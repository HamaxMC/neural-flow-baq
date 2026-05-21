import { useEffect, useRef, useState, useCallback } from 'react'
import { io } from 'socket.io-client'

const SOCKET_URL = 'http://localhost:5000'

export function useSocket() {
  const socketRef = useRef(null)
  const [connected, setConnected] = useState(false)
  const listenersRef = useRef({})

  useEffect(() => {
    const socket = io(SOCKET_URL, {
      transports: ['websocket', 'polling'],
      reconnectionAttempts: 10,
      reconnectionDelay: 1000,
    })

    socketRef.current = socket

    socket.on('connect', () => {
      setConnected(true)
      socket.emit('request_status')
    })

    socket.on('disconnect', () => setConnected(false))

    // Forward all events to registered listeners
    const proxyHandler = (event) => (...args) => {
      const cbs = listenersRef.current[event] || []
      cbs.forEach(cb => cb(...args))
    }

    const knownEvents = [
      'welcome', 'status_update',
      'sim_started', 'sim_step', 'sim_finished', 'sim_error',
      'training_phase', 'training_episode', 'training_complete', 'training_error',
      'compare_started', 'compare_progress', 'compare_result', 'compare_finished', 'compare_error',
    ]

    knownEvents.forEach(ev => socket.on(ev, proxyHandler(ev)))

    return () => {
      socket.disconnect()
    }
  }, [])

  const on = useCallback((event, callback) => {
    if (!listenersRef.current[event]) listenersRef.current[event] = []
    listenersRef.current[event].push(callback)
    return () => {
      listenersRef.current[event] = listenersRef.current[event].filter(cb => cb !== callback)
    }
  }, [])

  const emit = useCallback((event, data) => {
    socketRef.current?.emit(event, data)
  }, [])

  return { connected, on, emit }
}
