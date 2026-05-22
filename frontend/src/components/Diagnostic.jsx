import { useState } from 'react'
import { api } from '../api'

export default function Diagnostic({ appState, goTo }) {
  const {
    roleContext,
    diagnosticScenarios,
    diagnosticResponses,
    scenarioIndex,
    totalScenarios,
  } = appState

  const [response, setResponse] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const currentScenario = diagnosticScenarios[scenarioIndex]
  const isLast = scenarioIndex === totalScenarios - 1

  async function handleNext() {
    if (!response.trim()) return
    setLoading(true)
    setError('')

    const updatedResponses = [...diagnosticResponses, response.trim()]

    if (!isLast) {
      // Fetch next scenario
      try {
        const res = await api.post('/api/diagnostic/scenario', {
          scenario_index: scenarioIndex + 1,
        })
        goTo('diagnostic', {
          diagnosticScenarios: [...diagnosticScenarios, res.scenario],
          diagnosticResponses: updatedResponses,
          scenarioIndex: scenarioIndex + 1,
          totalScenarios: res.total,
        })
        setResponse('')
        setLoading(false)
      } catch (e) {
        setError('Something went wrong. Try again.')
        setLoading(false)
      }
    } else {
      // Final response — submit for analysis
      try {
        const result = await api.post('/api/diagnostic/complete', {
          role_context: roleContext || null,
          diagnostic_scenarios: [...diagnosticScenarios],
          diagnostic_responses: updatedResponses,
        })
        goTo('reflection', {
          reflectionData: result,
          sessionId: result.session_id,
          gapProfile: result.gap_profile,
          currentScenario: result.first_scenario,
          currentGapLabels: result.first_gap_labels,
        })
      } catch (e) {
        setError('Analysis failed. Try again.')
        setLoading(false)
      }
    }
  }

  if (loading && isLast) {
    return (
      <div className="screen screen-center">
        <p className="text-secondary">Analyzing your responses…</p>
      </div>
    )
  }

  return (
    <div className="screen">
      <div className="container">
        <p className="progress-text">
          Question {scenarioIndex + 1} of {totalScenarios}
        </p>
        <div className="card" style={{ marginBottom: 20 }}>
          <p style={{ fontSize: '1rem', lineHeight: 1.65 }}>{currentScenario}</p>
        </div>
        <textarea
          placeholder="Respond as you would in the moment."
          value={response}
          onChange={(e) => setResponse(e.target.value)}
          rows={6}
          disabled={loading}
        />
        <div className="row-end mt-16">
          <button
            className="btn-primary"
            onClick={handleNext}
            disabled={loading || !response.trim()}
          >
            {loading ? '…' : isLast ? 'Submit' : 'Next'}
          </button>
        </div>
        {error && <p className="error-msg">{error}</p>}
      </div>
    </div>
  )
}
