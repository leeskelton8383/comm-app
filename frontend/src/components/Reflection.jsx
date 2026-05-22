export default function Reflection({ appState, goTo }) {
  const { reflectionData, sessionId, gapProfile, currentScenario, currentGapLabels } = appState
  const { reflection_narrative, inferred_role, gap_profile } = reflectionData || {}

  const gaps = gap_profile || gapProfile || []
  const topTwo = gaps.slice(0, 2).map((g) => g.label).join(' and ')

  function startDrilling() {
    goTo('drill', {
      sessionId,
      currentScenario,
      currentGapLabels,
      gapProfile: gaps,
      repHistory: [],
    })
  }

  return (
    <div className="screen">
      <div className="container">
        {inferred_role && (
          <p className="text-secondary mb-16">
            Based on your responses, I'm treating you as{' '}
            <strong>{inferred_role}</strong>. That's what I'll use to flavor your scenarios
            — correct me if it's off.
          </p>
        )}

        <div className="card mb-16">
          <p style={{ lineHeight: 1.75 }}>{reflection_narrative}</p>
        </div>

        <div style={{ marginBottom: 24 }}>
          {gaps.map((gap) => (
            <div key={gap.label} className="mb-16">
              <p className="gap-label">{gap.label}</p>
              <p className="text-secondary" style={{ fontSize: 14, marginTop: 4 }}>
                {gap.description}
              </p>
            </div>
          ))}
        </div>

        {topTwo && (
          <p style={{ marginBottom: 24, color: 'var(--text-secondary)', fontSize: 14 }}>
            Ready to start drilling? I'll focus your first reps on{' '}
            <strong>{topTwo}</strong>.
          </p>
        )}

        <button className="btn-primary" onClick={startDrilling}>
          Start drilling
        </button>
      </div>
    </div>
  )
}
