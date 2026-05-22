import { useState, useEffect, useRef } from 'react'
import { api } from '../api'

function ScoreBadge({ score }) {
  const cls = score <= 3 ? 'score-red' : score <= 6 ? 'score-amber' : 'score-green'
  return <div className={`score-badge ${cls}`}>{score}</div>
}

function CompletedRep({ rep }) {
  return (
    <div className="card" style={{ marginBottom: 16 }}>
      <p className="text-secondary" style={{ fontSize: 12, marginBottom: 8 }}>
        Rep {rep.rep_number} · {rep.gap_labels.join(', ')}
      </p>
      <p style={{ fontSize: 14, lineHeight: 1.65, marginBottom: 12 }}>{rep.scenario}</p>
      <p style={{ fontSize: 14, color: 'var(--text-secondary)', marginBottom: 12, fontStyle: 'italic' }}>
        {rep.user_response}
      </p>
      <div className="row" style={{ alignItems: 'flex-start', gap: 16 }}>
        <ScoreBadge score={rep.score} />
        <p style={{ fontSize: 14, lineHeight: 1.6 }}>{rep.feedback}</p>
      </div>
    </div>
  )
}

export default function Drill({ appState, goTo }) {
  const {
    sessionId: initialSessionId,
    currentScenario: initialScenario,
    currentGapLabels: initialGapLabels,
    gapProfile,
  } = appState

  const [sessionId, setSessionId] = useState(initialSessionId || null)
  const [scenario, setScenario] = useState(initialScenario || null)
  const [gapLabels, setGapLabels] = useState(initialGapLabels || [])
  const [completedReps, setCompletedReps] = useState([])
  const [response, setResponse] = useState('')
  const [manualOverride, setManualOverride] = useState('')
  const [loading, setLoading] = useState(false)
  const [nudgePending, setNudgePending] = useState(false)
  const [error, setError] = useState('')
  const [initLoading, setInitLoading] = useState(!initialSessionId)
  const bottomRef = useRef(null)

  // Returning user — need to create a new session
  useEffect(() => {
    if (!initialSessionId) {
      api.post('/api/session/new', {})
        .then((res) => {
          setSessionId(res.session_id)
          setScenario(res.next_scenario)
          setGapLabels(res.next_gap_labels)
          setInitLoading(false)
        })
        .catch(() => {
          setError('Could not start session. Refresh and try again.')
          setInitLoading(false)
        })
    }
  }, [initialSessionId])

  // Scroll to bottom after each rep is added
  useEffect(() => {
    if (completedReps.length > 0) {
      bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
    }
  }, [completedReps.length])

  async function handleSubmit() {
    if (!response.trim() || !scenario) return
    setLoading(true)
    setError('')
    try {
      const res = await api.post('/api/drill/respond', {
        session_id: sessionId,
        scenario,
        gap_labels: gapLabels,
        user_response: response.trim(),
        manual_gap_override: manualOverride || null,
      })

      const finishedRep = {
        rep_number: res.rep_number,
        scenario,
        gap_labels: gapLabels,
        user_response: response.trim(),
        score: res.score,
        feedback: res.feedback,
        clean: res.clean,
      }

      setCompletedReps((prev) => [...prev, finishedRep])
      setResponse('')
      setManualOverride('')

      if (res.nudge_pending) {
        setNudgePending(true)
        setScenario(null)
      } else {
        setScenario(res.next_scenario)
        setGapLabels(res.next_gap_labels)
      }
    } catch (e) {
      setError('Something went wrong. Try again.')
    } finally {
      setLoading(false)
    }
  }

  async function handleKeepGoing() {
    setLoading(true)
    setNudgePending(false)
    setError('')
    try {
      const res = await api.post('/api/session/continue', { session_id: sessionId })
      setScenario(res.next_scenario)
      setGapLabels(res.next_gap_labels)
    } catch (e) {
      setError('Something went wrong.')
    } finally {
      setLoading(false)
    }
  }

  async function handleStopAndReflect() {
    setLoading(true)
    setError('')
    try {
      const res = await api.post('/api/session/reflect', { session_id: sessionId })
      goTo('session-reflection', {
        reflectData: res,
        sessionId,
        gapProfile,
      })
    } catch (e) {
      setError('Something went wrong.')
      setLoading(false)
    }
  }

  if (initLoading) {
    return (
      <div className="screen screen-center">
        <p className="text-secondary">Loading your session…</p>
      </div>
    )
  }

  const gapOptions = (gapProfile || []).map((g) => g.label)

  return (
    <div className="screen">
      <div className="container">
        {/* Completed reps — stay visible */}
        {completedReps.map((rep) => (
          <CompletedRep key={rep.rep_number} rep={rep} />
        ))}

        <hr className="divider" />

        {/* Nudge UI */}
        {nudgePending && (
          <div className="card" style={{ textAlign: 'center' }}>
            <p style={{ marginBottom: 20, color: 'var(--text-secondary)' }}>
              You've done {completedReps.length} reps this session.
            </p>
            <div className="row" style={{ justifyContent: 'center', gap: 16 }}>
              <button
                className="btn-secondary"
                onClick={handleKeepGoing}
                disabled={loading}
              >
                Keep going
              </button>
              <button
                className="btn-primary"
                onClick={handleStopAndReflect}
                disabled={loading}
              >
                Stop and reflect
              </button>
            </div>
          </div>
        )}

        {/* Active scenario */}
        {!nudgePending && scenario && (
          <>
            <div className="card" style={{ marginBottom: 16 }}>
              <p style={{ fontSize: '1rem', lineHeight: 1.65 }}>{scenario}</p>
            </div>

            <textarea
              placeholder="Respond as you would in the moment."
              value={response}
              onChange={(e) => setResponse(e.target.value)}
              rows={6}
              disabled={loading}
            />

            <div className="row-between mt-16" style={{ alignItems: 'center' }}>
              <div className="row-end" style={{ gap: 8 }}>
                {gapOptions.length > 0 && (
                  <select
                    value={manualOverride}
                    onChange={(e) => setManualOverride(e.target.value)}
                    disabled={loading}
                    title="Drill a specific gap"
                  >
                    <option value="">Auto (recommended)</option>
                    {gapOptions.map((label) => (
                      <option key={label} value={label}>{label}</option>
                    ))}
                  </select>
                )}
              </div>
              <button
                className="btn-primary"
                onClick={handleSubmit}
                disabled={loading || !response.trim()}
              >
                {loading ? 'Scoring…' : 'Submit'}
              </button>
            </div>
          </>
        )}

        {error && <p className="error-msg mt-8">{error}</p>}

        {/* Reflect link always available after at least one rep */}
        {completedReps.length > 0 && !nudgePending && (
          <div className="row-end mt-24">
            <button
              className="btn-link"
              onClick={handleStopAndReflect}
              disabled={loading}
            >
              Stop and reflect
            </button>
          </div>
        )}

        <div ref={bottomRef} />
      </div>
    </div>
  )
}
