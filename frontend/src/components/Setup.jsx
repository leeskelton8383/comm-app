import { useState } from 'react'
import { api } from '../api'

export default function Setup({ appState, goTo }) {
  const [roleContext, setRoleContext] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function start(role) {
    setLoading(true)
    setError('')
    try {
      const res = await api.post('/api/diagnostic/scenario', {
        scenario_index: 0,
        role_context: role || null,
      })
      goTo('diagnostic', {
        roleContext: role || null,
        diagnosticScenarios: [res.scenario],
        diagnosticResponses: [],
        scenarioIndex: 0,
        totalScenarios: res.total,
      })
    } catch (e) {
      setError('Something went wrong. Try again.')
      setLoading(false)
    }
  }

  return (
    <div className="screen">
      <div className="container" style={{ maxWidth: 560 }}>
        <h1 style={{ marginBottom: 24 }}>Before we start</h1>
        <p>
          Tell me your role and industry if you want more tailored scenarios — or skip it.
        </p>
        <div className="mt-16 mb-8">
          <input
            type="text"
            placeholder="e.g. Product manager at a B2B SaaS company"
            value={roleContext}
            onChange={(e) => setRoleContext(e.target.value)}
            disabled={loading}
          />
        </div>
        <div className="row-between mt-16">
          <button
            className="btn-link"
            onClick={() => start(null)}
            disabled={loading}
          >
            Skip
          </button>
          <button
            className="btn-primary"
            onClick={() => start(roleContext.trim())}
            disabled={loading}
          >
            {loading ? 'Starting…' : 'Start diagnostic'}
          </button>
        </div>
        {error && <p className="error-msg">{error}</p>}
      </div>
    </div>
  )
}
