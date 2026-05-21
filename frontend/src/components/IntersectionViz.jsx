import React from 'react'

export default function IntersectionViz({ phase, queueNS, queueEW, phaseTime }) {
  const nsGreen = phase === 0
  const ewGreen = phase === 1

  const maxQ = 30
  const nsH = Math.min(1, queueNS / maxQ)
  const ewH = Math.min(1, queueEW / maxQ)

  const nsColor = nsGreen ? '#22c55e' : '#ef4444'
  const ewColor = ewGreen ? '#22c55e' : '#ef4444'

  return (
    <svg viewBox="0 0 200 200" className="intersection-svg" style={{ width: '100%', maxWidth: 220 }}>
      {/* Road surface */}
      <rect x="80" y="0"   width="40" height="200" fill="#1b2330"/>
      <rect x="0"  y="80"  width="200" height="40" fill="#1b2330"/>

      {/* Road lines NS */}
      <line x1="100" y1="5"   x2="100" y2="75"  stroke="#435a6f" strokeWidth="1" strokeDasharray="8 6"/>
      <line x1="100" y1="125" x2="100" y2="195" stroke="#435a6f" strokeWidth="1" strokeDasharray="8 6"/>
      {/* Road lines EW */}
      <line x1="5"   y1="100" x2="75"  y2="100" stroke="#435a6f" strokeWidth="1" strokeDasharray="8 6"/>
      <line x1="125" y1="100" x2="195" y2="100" stroke="#435a6f" strokeWidth="1" strokeDasharray="8 6"/>

      {/* Intersection box */}
      <rect x="80" y="80" width="40" height="40" fill="#141920" stroke="#2a3d52" strokeWidth="1"/>

      {/* Queue bars NS */}
      <rect x="84" y={80 - nsH * 50} width="14" height={nsH * 50}
            fill={nsColor} opacity="0.7" rx="2"/>
      <rect x="102" y="125" width="14" height={nsH * 50}
            fill={nsColor} opacity="0.7" rx="2"/>

      {/* Queue bars EW */}
      <rect x={80 - ewH * 50} y="84" width={ewH * 50} height="14"
            fill={ewColor} opacity="0.7" rx="2"/>
      <rect x="125" y="102" width={ewH * 50} height="14"
            fill={ewColor} opacity="0.7" rx="2"/>

      {/* Traffic lights */}
      {/* NS traffic light */}
      <rect x="70" y="68" width="9" height="16" rx="2" fill="#0f1318" stroke="#2a3d52" strokeWidth="0.5"/>
      <circle cx="74.5" cy="72" r="2.5" fill={nsGreen ? '#22c55e' : '#333'} opacity={nsGreen ? 1 : 0.4}/>
      <circle cx="74.5" cy="79" r="2.5" fill={!nsGreen ? '#ef4444' : '#333'} opacity={!nsGreen ? 1 : 0.4}/>

      {/* EW traffic light */}
      <rect x="116" y="70" width="16" height="9" rx="2" fill="#0f1318" stroke="#2a3d52" strokeWidth="0.5"/>
      <circle cx="120" cy="74.5" r="2.5" fill={ewGreen ? '#22c55e' : '#333'} opacity={ewGreen ? 1 : 0.4}/>
      <circle cx="127" cy="74.5" r="2.5" fill={!ewGreen ? '#ef4444' : '#333'} opacity={!ewGreen ? 1 : 0.4}/>

      {/* Labels */}
      <text x="100" y="14"  textAnchor="middle" fill="#7a91a8" fontSize="9" fontFamily="'Space Mono', monospace">N</text>
      <text x="100" y="196" textAnchor="middle" fill="#7a91a8" fontSize="9" fontFamily="'Space Mono', monospace">S</text>
      <text x="8"   y="103" textAnchor="middle" fill="#7a91a8" fontSize="9" fontFamily="'Space Mono', monospace">W</text>
      <text x="194" y="103" textAnchor="middle" fill="#7a91a8" fontSize="9" fontFamily="'Space Mono', monospace">E</text>

      {/* Queue numbers */}
      <text x="92" y="22" textAnchor="middle" fill={nsColor} fontSize="8" fontFamily="'Space Mono', monospace">{Math.round(queueNS)}</text>
      <text x="22" y="103" textAnchor="middle" fill={ewColor} fontSize="8" fontFamily="'Space Mono', monospace">{Math.round(queueEW)}</text>

      {/* Phase timer */}
      <text x="100" y="104" textAnchor="middle" fill="#f59e0b" fontSize="9" fontFamily="'Space Mono', monospace" fontWeight="bold">
        {phaseTime}s
      </text>
    </svg>
  )
}
