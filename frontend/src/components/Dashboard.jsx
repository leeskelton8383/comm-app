import { useState, useEffect } from 'react'
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
  ResponsiveContainer,
} from 'recharts'
import { api } from '../api'

function trendSymbol(dir) {
  return dir === 'up' ? '↑' : dir === 'down' ? '↓' : '→'
}

function trendClass(dir) {
  return `trend-${dir}`
}

function GapChart({ label, sessions, trend }) {
  // Build continuous rep series with session boundary markers
  let repOffset = 0
  const chartData = []
  const boundaries = [] // x values where sessions start (except first)

  sessions.forEach((session, si) => {
    const reps = (session.reps || []).filter((r) => (r.gap_labels || []).includes(label))
    if (si > 0 && reps.length > 0) {
      boundaries.push(repOffset + 1)
    }
    reps.forEach((rep) => {
      repOffset++
      chartData.push({ rep: repOffset, score: rep.score })
    })
  })

  const totalReps = chartData.length
  if (totalReps === 0) return null

  // Plateau detection: last 4 sessions avg within ±0.5
  const sessionAvgs = sessions.map((s) => {
    const reps = (s.reps || []).filter((r) => (r.gap_labels || []).includes(label))
    if (!reps.length) return null
    return reps.reduce((a, r) => a + r.score, 0) / reps.length
  }).filter((x) => x !== null)

  const plateau =
    sessionAvgs.length >= 4 &&
    sessionAvgs.slice(-4).every(
      (avg) => Math.abs(avg - sessionAvgs[sessionAvgs.length - 1]) <= 0.5
    )

  // Regression flag: last session avg dropped 1.5+ vs previous
  const lastTwoAvgs = sessionAvgs.slice(-2)
  const regressed =
    lastTwoAvgs.length === 2 && lastTwoAvgs[0] - lastTwoAvgs[1] >= 1.5

  const t = trend?.[label]

  return (
    <div className="card" style={{ marginBottom: 24 }}>
      <div className="row-between" style={{ marginBottom: 12 }}>
        <h3>{label}</h3>
        {t && (
          <span className={trendClass(t.direction)} style={{ fontSize: 13 }}>
            {trendSymbol(t.direction)} {t.delta > 0 ? '+' : ''}{t.delta}
          </span>
        )}
      </div>
      <ResponsiveContainer width="100%" height={180}>
        <LineChart data={chartData} margin={{ top: 4, right: 8, bottom: 0, left: -16 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
          <XAxis dataKey="rep" tick={{ fontSize: 11 }} />
          <YAxis domain={[0, 10]} tick={{ fontSize: 11 }} />
          <Tooltip
            contentStyle={{ fontSize: 12 }}
            formatter={(v) => [v, 'Score']}
            labelFormatter={(l) => `Rep ${l}`}
          />
          {boundaries.map((x) => (
            <ReferenceLine key={x} x={x} stroke="var(--border)" strokeDasharray="4 2" />
          ))}
          <Line
            type="linear"
            dataKey="score"
            stroke="var(--accent)"
            strokeWidth={1.5}
            dot={{ r: 4, fill: 'var(--accent)' }}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
      {plateau && (
        <p className="text-secondary mt-8" style={{ fontSize: 13 }}>
          This gap has been flat for 4 sessions. Try drilling it manually with a different scenario type.
        </p>
      )}
      {regressed && (
        <p className="text-secondary mt-8" style={{ fontSize: 13, color: 'var(--amber)' }}>
          {label} dipped this session — likely situational. Your overall trend is still positive.
        </p>
      )}
    </div>
  )
}

export default function Dashboard({ appState, goTo }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [exporting, setExporting] = useState(false)

  useEffect(() => {
    api.get('/api/dashboard')
      .then(setData)
      .catch(() => setError('Could not load dashboard.'))
      .finally(() => setLoading(false))
  }, [])

  async function handleExport() {
    setExporting(true)
    try {
      const res = await api.get('/api/export')
      const blob = new Blob([res.markdown], { type: 'text/markdown' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = 'communication-practice-summary.md'
      a.click()
      URL.revokeObjectURL(url)
    } catch (_) {}
    setExporting(false)
  }

  if (loading) {
    return <div className="screen screen-center"><p className="text-secondary">Loading…</p></div>
  }

  if (error) {
    return <div className="screen screen-center"><p className="error-msg">{error}</p></div>
  }

  const { gap_profile = [], sessions = [], trend = {} } = data || {}
  const totalReps = sessions.reduce((n, s) => n + (s.reps || []).length, 0)

  return (
    <div className="screen">
      <div className="container">
        <div className="row-between" style={{ marginBottom: 24 }}>
          <h1>Progress</h1>
          <button className="btn-secondary" onClick={handleExport} disabled={exporting}>
            {exporting ? '…' : 'Export summary'}
          </button>
        </div>

        {totalReps < 10 && (
          <p className="text-secondary mb-16" style={{ fontSize: 13 }}>
            Scores stabilize after ~10 reps — early variance is normal.
          </p>
        )}

        {gap_profile.map((gap) => (
          <GapChart
            key={gap.label}
            label={gap.label}
            sessions={sessions}
            trend={trend}
          />
        ))}

        <div className="row-end mt-8">
          <button className="btn-primary" onClick={() => goTo('drill')}>
            Back to drilling
          </button>
        </div>
      </div>
    </div>
  )
}
