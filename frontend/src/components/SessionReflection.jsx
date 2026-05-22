import { useState, useEffect } from 'react'
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Dot,
} from 'recharts'
import { api } from '../api'

function ScoreDot(props) {
  const { cx, cy, payload } = props
  const color = payload.score >= 8 ? '#2e7d32' : '#e65100'
  return <Dot cx={cx} cy={cy} r={5} fill={color} stroke="none" />
}

function TrendIndicator({ trend, gapProfile }) {
  if (!trend || Object.keys(trend).length === 0) return null
  // Overall trend: average of all gap deltas
  const deltas = Object.values(trend).map((t) => t.delta)
  if (!deltas.length) return null
  const avg = deltas.reduce((a, b) => a + b, 0) / deltas.length
  const dir = avg > 0.5 ? 'up' : avg < -0.5 ? 'down' : 'flat'
  const arrow = dir === 'up' ? '↑' : dir === 'down' ? '↓' : '→'
  const cls = `trend-${dir}`
  return (
    <span>
      <span className={cls}>{arrow}</span>{' '}
      {avg > 0 ? '+' : ''}{avg.toFixed(1)} vs last session
    </span>
  )
}

export default function SessionReflection({ appState, goTo }) {
  const { reflectData, sessionId, gapProfile } = appState
  const { narrative, stats } = reflectData || {}
  const [dashboardData, setDashboardData] = useState(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    api.get('/api/dashboard').then(setDashboardData).catch(() => {})
  }, [])

  async function handleKeepDrilling() {
    setLoading(true)
    try {
      const res = await api.post('/api/session/continue', { session_id: sessionId })
      goTo('drill', {
        sessionId,
        currentScenario: res.next_scenario,
        currentGapLabels: res.next_gap_labels,
        gapProfile,
      })
    } catch (_) {
      setLoading(false)
    }
  }

  if (!stats) return null

  const {
    total_reps,
    clean_reps,
    most_common_gap,
    gap_frequency,
    best_rep,
    scores_per_rep,
  } = stats

  const chartData = (scores_per_rep || []).map((p) => ({ rep: p.rep, score: p.score }))
  const maxGapCount = Math.max(...Object.values(gap_frequency || {}), 1)
  const sortedGaps = Object.entries(gap_frequency || {}).sort((a, b) => b[1] - a[1])
  const trend = dashboardData?.trend

  return (
    <div className="screen">
      <div className="container">
        {/* Stats row */}
        <div className="stat-cards">
          <div className="stat-card">
            <div className="stat-card-value">{total_reps}</div>
            <div className="stat-card-label">Reps completed</div>
          </div>
          <div className="stat-card">
            <div className="stat-card-value">{clean_reps}</div>
            <div className="stat-card-label">Clean answers</div>
          </div>
          <div className="stat-card">
            <div className="stat-card-value" style={{ fontSize: '1rem' }}>{most_common_gap}</div>
            <div className="stat-card-label">Most common gap</div>
          </div>
          <div className="stat-card">
            <div className="stat-card-value" style={{ fontSize: '1rem' }}>
              <TrendIndicator trend={trend} gapProfile={gapProfile} />
              {!trend && '—'}
            </div>
            <div className="stat-card-label">vs last session</div>
          </div>
        </div>

        {/* Narrative */}
        {narrative && (
          <div className="card mb-16">
            <p style={{ lineHeight: 1.75 }}>{narrative}</p>
          </div>
        )}

        {/* Line chart */}
        {chartData.length > 0 && (
          <div className="card mb-16">
            <h3 style={{ marginBottom: 12 }}>Score per rep</h3>
            <ResponsiveContainer width="100%" height={200}>
              <LineChart data={chartData} margin={{ top: 4, right: 8, bottom: 0, left: -16 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="rep" tick={{ fontSize: 12 }} />
                <YAxis domain={[0, 10]} tick={{ fontSize: 12 }} />
                <Tooltip
                  contentStyle={{ fontSize: 13 }}
                  formatter={(v) => [v, 'Score']}
                  labelFormatter={(l) => `Rep ${l}`}
                />
                <Line
                  type="linear"
                  dataKey="score"
                  stroke="var(--accent)"
                  strokeWidth={1.5}
                  dot={<ScoreDot />}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}

        {/* Gap frequency */}
        {sortedGaps.length > 0 && (
          <div className="card mb-16">
            <h3 style={{ marginBottom: 12 }}>Gap frequency</h3>
            {sortedGaps.map(([label, count]) => (
              <div key={label} className="freq-bar-row">
                <span className={`freq-bar-label ${count > total_reps * 0.5 ? 'hot' : ''}`}>
                  {label}
                </span>
                <div className="freq-bar-track">
                  <div
                    className="freq-bar-fill"
                    style={{ width: `${(count / maxGapCount) * 100}%` }}
                  />
                </div>
                <span className="freq-bar-count">{count}</span>
              </div>
            ))}
          </div>
        )}

        {/* Best rep */}
        {best_rep && (
          <div className="card mb-16">
            <h3 style={{ marginBottom: 8 }}>Best rep</h3>
            <blockquote className="best-rep-quote">{best_rep.user_response}</blockquote>
            <p className="text-secondary" style={{ fontSize: 12 }}>
              Rep {best_rep.rep_number} · {best_rep.scenario.split(' ').slice(0, 8).join(' ')}… ·{' '}
              {(best_rep.gap_labels || []).join(', ')}
            </p>
          </div>
        )}

        <div className="row" style={{ justifyContent: 'flex-end', gap: 12, marginTop: 8 }}>
          <button
            className="btn-secondary"
            onClick={() => goTo('dashboard')}
          >
            See full progress
          </button>
          <button
            className="btn-primary"
            onClick={handleKeepDrilling}
            disabled={loading}
          >
            {loading ? '…' : 'Keep drilling'}
          </button>
        </div>
      </div>
    </div>
  )
}
