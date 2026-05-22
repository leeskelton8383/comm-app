"""
Orchestrator
------------
LangGraph state machine that manages session flow and routes
between the four prompt modules.

The orchestrator owns:
  - Session state (phase, gap profile, running summary, rep history)
  - Routing logic (which module to call next)
  - Firestore reads/writes (via firestore_client)
  - Session boundary detection (nudge trigger, reflection trigger)

The orchestrator does NOT:
  - Generate content (that's the prompt modules)
  - Make UI decisions (that's the frontend)
  - Score responses (that's the scorer)

Phases:
  diagnostic  → user answering diagnostic scenarios
  drilling    → user doing drill reps
  reflection  → post-session reflection

State transitions:
  diagnostic → drilling     (after diagnostic_analyzer runs and profile is stored)
  drilling   → reflection   (user requests reflect, or nudge accepted)
  reflection → drilling     (user continues after reflection)
"""

from typing import Annotated, Literal
from pydantic import BaseModel, Field
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
import uuid

from prompts import diagnostic_analyzer, scenario_generator, scorer, summary_updater
from firestore_client import (
    get_user, update_user, create_session, get_session,
    append_rep, update_session_narrative
)


# ─── State ────────────────────────────────────────────────────────────────────

class GapItem(BaseModel):
    label: str
    description: str
    severity: Literal["primary", "secondary"]
    evidence: list[str] = []


class Rep(BaseModel):
    rep_number: int
    scenario: str
    gap_labels: list[str]
    user_response: str
    score: int
    evidence: str
    clean: bool
    manual_override: bool
    feedback: str


class SessionState(BaseModel):
    # Identity
    uid: str
    session_id: str = Field(default_factory=lambda: str(uuid.uuid4()))

    # Phase
    phase: Literal["diagnostic", "drilling", "reflection"] = "diagnostic"

    # User context
    role_context: str | None = None
    role_source: Literal["explicit", "inferred"] | None = None

    # Gap profile — set after diagnostic
    gap_profile: list[GapItem] = []

    # Running summary — updated after every rep
    running_summary: str = ""

    # Diagnostic accumulation
    diagnostic_scenarios: list[str] = []
    diagnostic_responses: list[str] = []
    diagnostic_complete: bool = False

    # Drill state
    rep_history: list[Rep] = []
    current_scenario: str | None = None
    current_gap_labels: list[str] = []
    current_gap_target: str | None = None  # manually overridden gap if set

    # Session control
    nudge_pending: bool = False     # True when nudge should fire (every 5 reps)
    reflect_requested: bool = False # True when user chose "stop and reflect"

    # Output fields — set by nodes, read by API layer
    next_scenario: str | None = None
    last_feedback: str | None = None
    last_score: int | None = None
    reflection_narrative: str | None = None
    reflection_stats: dict | None = None


# ─── Nodes ────────────────────────────────────────────────────────────────────

def node_run_diagnostic_analyzer(state: SessionState) -> dict:
    """
    Runs after all diagnostic responses are collected.
    Calls diagnostic_analyzer, stores gap profile, transitions to drilling.
    """
    responses = [
        {"scenario": s, "response": r}
        for s, r in zip(state.diagnostic_scenarios, state.diagnostic_responses)
    ]

    result = diagnostic_analyzer.run(
        diagnostic_responses=responses,
        role_context=state.role_context
    )

    gap_profile = [GapItem(**g) for g in result["gap_profile"]]

    # Infer role if not provided explicitly
    role_context = state.role_context
    role_source = state.role_source
    if not role_context and result.get("inferred_role"):
        role_context = result["inferred_role"]
        role_source = "inferred"

    # Initialize running summary from the primary gap description
    # Summary updater will refine it after first rep
    primary_gap = next((g for g in gap_profile if g.severity == "primary"), gap_profile[0])
    initial_summary = primary_gap.description

    # Persist to Firestore
    update_user(state.uid, {
        "gap_profile": [g.model_dump() for g in gap_profile],
        "running_summary": initial_summary,
        "role_context": role_context,
        "role_source": role_source,
        "diagnostic_complete": True
    })

    return {
        "gap_profile": gap_profile,
        "running_summary": initial_summary,
        "role_context": role_context,
        "role_source": role_source,
        "diagnostic_complete": True,
        "phase": "drilling",
        "reflection_narrative": result["reflection_narrative"]
    }


def node_generate_scenario(state: SessionState) -> dict:
    """
    Generates the next drill scenario.
    Uses manual override gap if set, otherwise uses weighting algorithm
    to select the target gap.
    """
    gap_target = state.current_gap_target or _select_gap_by_weight(state)

    # Find the gap description from the profile
    gap_item = next((g for g in state.gap_profile if g.label == gap_target), None)
    if not gap_item:
        # Fallback to first gap
        gap_item = state.gap_profile[0]
        gap_target = gap_item.label

    # Build prior scenario list to prevent repetition
    prior_scenarios = [r.scenario for r in state.rep_history]

    result = scenario_generator.run(
        gap_label=gap_target,
        gap_description=gap_item.description,
        role_context=state.role_context,
        prior_scenarios=prior_scenarios
    )

    return {
        "current_scenario": result["scenario"],
        "current_gap_labels": result["gap_labels"],
        "next_scenario": result["scenario"],
        "current_gap_target": None  # clear manual override after use
    }


def node_score_response(state: SessionState) -> dict:
    """
    Scores the user's response to the current scenario.
    Runs scorer, then runs summary_updater.
    Appends rep to history and persists to Firestore.
    """
    rep_number = len(state.rep_history) + 1
    is_manual = state.current_gap_target is not None

    score_result = scorer.run(
        scenario=state.current_scenario,
        gap_labels=state.current_gap_labels,
        gap_profile=[g.model_dump() for g in state.gap_profile],
        running_summary=state.running_summary,
        user_response=state.rep_history[-1].user_response  # last appended (see note)
    )

    # Update running summary
    summary_result = summary_updater.run(
        current_summary=state.running_summary,
        gap_label=state.current_gap_labels[0],
        score=score_result["score"],
        evidence=score_result["evidence"],
        gap_profile=[g.model_dump() for g in state.gap_profile]
    )

    # Build rep record
    rep = Rep(
        rep_number=rep_number,
        scenario=state.current_scenario,
        gap_labels=state.current_gap_labels,
        user_response=state.rep_history[-1].user_response,
        score=score_result["score"],
        evidence=score_result["evidence"],
        clean=score_result["clean"],
        manual_override=is_manual,
        feedback=score_result["feedback"]
    )

    updated_history = state.rep_history[:-1] + [rep]  # replace placeholder with scored rep

    # Nudge check — every 5 reps
    nudge_pending = rep_number % 5 == 0

    # Persist rep to Firestore
    append_rep(state.uid, state.session_id, rep.model_dump())
    update_user(state.uid, {"running_summary": summary_result["updated_summary"]})

    return {
        "rep_history": updated_history,
        "running_summary": summary_result["updated_summary"],
        "last_score": score_result["score"],
        "last_feedback": score_result["feedback"],
        "nudge_pending": nudge_pending
    }


def node_generate_reflection(state: SessionState) -> dict:
    """
    Generates session reflection narrative and stats.
    Called when user chooses to stop and reflect.
    """
    reps = state.rep_history
    if not reps:
        return {"reflection_narrative": "No reps this session yet.", "reflection_stats": {}}

    # Session stats
    total_reps = len(reps)
    clean_reps = sum(1 for r in reps if r.clean)

    # Gap frequency
    gap_freq: dict[str, int] = {}
    for r in reps:
        for label in r.gap_labels:
            gap_freq[label] = gap_freq.get(label, 0) + 1
    most_common_gap = max(gap_freq, key=gap_freq.get) if gap_freq else None

    # Best rep
    best_rep = max(reps, key=lambda r: r.score)

    # Per-gap average this session vs prior (for trend)
    # Prior session data fetched from Firestore by API layer — passed in if available
    # Trend calculation is done in the API layer with full session history

    # Generate narrative using the scorer's evidence trail
    rep_summaries = "\n".join([
        f"Rep {r.rep_number} (score {r.score}): {r.evidence}"
        for r in reps
    ])

    from anthropic import Anthropic
    client = Anthropic()

    narrative_prompt = f"""Write a 3-5 sentence coaching narrative summarizing this drill session.

Gap profile labels: {', '.join([g.label for g in state.gap_profile])}
Running summary (current behavioral baseline): {state.running_summary}

Rep results:
{rep_summaries}

Rules:
- Reference specific rep numbers and specific language from the evidence
- Name gaps by their labels
- End with ONE clear priority for next session
- Do not use generic encouragement
- Do not mention scores directly — describe what happened behaviorally
- Tone: direct, observational, coach-like

Return plain text only. No JSON."""

    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=300,
        messages=[{"role": "user", "content": narrative_prompt}]
    )

    narrative = response.content[0].text.strip()

    stats = {
        "total_reps": total_reps,
        "clean_reps": clean_reps,
        "most_common_gap": most_common_gap,
        "gap_frequency": gap_freq,
        "best_rep": best_rep.model_dump(),
        "scores_per_rep": [{"rep": r.rep_number, "score": r.score} for r in reps]
    }

    # Persist narrative
    update_session_narrative(state.uid, state.session_id, narrative)

    return {
        "reflection_narrative": narrative,
        "reflection_stats": stats,
        "reflect_requested": False,
        "nudge_pending": False
    }


# ─── Routing ──────────────────────────────────────────────────────────────────

def route_after_diagnostic(state: SessionState) -> str:
    if state.diagnostic_complete:
        return "generate_scenario"
    return "await_diagnostic_response"  # stays in diagnostic phase


def route_after_score(state: SessionState) -> str:
    if state.reflect_requested:
        return "generate_reflection"
    if state.nudge_pending:
        return "await_nudge_response"  # API layer handles nudge, then routes back
    return "await_drill_response"


def route_after_reflection(state: SessionState) -> str:
    # After reflection, user either continues drilling or ends session
    # Frontend handles this — orchestrator returns to idle
    return END


# ─── Weighting algorithm ──────────────────────────────────────────────────────

def _select_gap_by_weight(state: SessionState) -> str:
    """
    Selects target gap for next rep using weighted distribution.

    Weights:
      primary gap:    40%
      secondary gap:  25%
      tertiary gap:   15%  (if exists)
      wild card:      10%  (rotates through all gaps)
      strength check: 10%  (lowest-frequency gap — regression detection)

    Weights shift when a gap shows consistent improvement:
      if primary gap avg score >= 7 over last 3 reps → drop to 25%, promote secondary to 40%

    Manual override bypasses this entirely.
    """
    import random

    if not state.gap_profile:
        return ""

    primary = state.gap_profile[0]
    secondary = state.gap_profile[1] if len(state.gap_profile) > 1 else primary
    tertiary = state.gap_profile[2] if len(state.gap_profile) > 2 else secondary

    # Check if primary gap is improving — shift weights if so
    primary_recent = [
        r.score for r in state.rep_history[-3:]
        if primary.label in r.gap_labels
    ]
    primary_improving = len(primary_recent) >= 3 and sum(primary_recent) / len(primary_recent) >= 7

    if primary_improving:
        weights = [
            (primary.label, 25),
            (secondary.label, 40),
            (tertiary.label, 20),
            (primary.label, 15),   # wild card stays in rotation
        ]
    else:
        weights = [
            (primary.label, 40),
            (secondary.label, 25),
            (tertiary.label, 15),
            (secondary.label, 10),  # wild card
            (primary.label, 10),    # strength check
        ]

    labels = [w[0] for w in weights]
    probabilities = [w[1] / 100 for w in weights]

    return random.choices(labels, weights=probabilities, k=1)[0]


# ─── Graph construction ───────────────────────────────────────────────────────

def build_graph():
    graph = StateGraph(SessionState)

    graph.add_node("run_diagnostic_analyzer", node_run_diagnostic_analyzer)
    graph.add_node("generate_scenario", node_generate_scenario)
    graph.add_node("score_response", node_score_response)
    graph.add_node("generate_reflection", node_generate_reflection)

    # Diagnostic phase
    graph.add_conditional_edges(
        "run_diagnostic_analyzer",
        route_after_diagnostic
    )

    # Drill phase
    graph.add_edge("generate_scenario", END)  # pause — wait for user response via API

    graph.add_conditional_edges(
        "score_response",
        route_after_score
    )

    # Reflection
    graph.add_conditional_edges(
        "generate_reflection",
        route_after_reflection
    )

    graph.set_entry_point("run_diagnostic_analyzer")

    return graph.compile()


# ─── Public API ───────────────────────────────────────────────────────────────
# These functions are called by FastAPI routes in main.py

compiled_graph = build_graph()


def handle_diagnostic_complete(uid: str, diagnostic_scenarios: list[str], diagnostic_responses: list[str], role_context: str | None = None) -> dict:
    """
    Called when user submits final diagnostic response.
    Runs analyzer, stores profile, returns reflection narrative + first scenario.
    """
    session_id = str(uuid.uuid4())
    create_session(uid, session_id)

    state = SessionState(
        uid=uid,
        session_id=session_id,
        role_context=role_context,
        role_source="explicit" if role_context else None,
        diagnostic_scenarios=diagnostic_scenarios,
        diagnostic_responses=diagnostic_responses,
    )

    result = node_run_diagnostic_analyzer(state)
    state = state.model_copy(update=result)

    # Generate first scenario
    scenario_result = node_generate_scenario(state)

    return {
        "session_id": session_id,
        "gap_profile": [g.model_dump() for g in state.gap_profile],
        "reflection_narrative": result["reflection_narrative"],
        "inferred_role": state.role_context if state.role_source == "inferred" else None,
        "first_scenario": scenario_result["next_scenario"],
        "first_gap_labels": scenario_result["current_gap_labels"]
    }


def handle_drill_response(
    uid: str,
    session_id: str,
    scenario: str,
    gap_labels: list[str],
    user_response: str,
    manual_gap_override: str | None = None
) -> dict:
    """
    Called when user submits a drill response.
    Scores it, updates summary, generates next scenario (unless nudge pending).
    Returns score, feedback, and next scenario (or nudge flag).
    """
    # Load current state from Firestore
    user_data = get_user(uid)
    session_data = get_session(uid, session_id)

    gap_profile = [GapItem(**g) for g in user_data["gap_profile"]]
    running_summary = user_data["running_summary"]
    existing_reps = [Rep(**r) for r in session_data.get("reps", [])]

    # Build placeholder rep with response (scorer will fill in score/evidence/feedback)
    placeholder_rep = Rep(
        rep_number=len(existing_reps) + 1,
        scenario=scenario,
        gap_labels=gap_labels,
        user_response=user_response,
        score=0,
        evidence="",
        clean=False,
        manual_override=manual_gap_override is not None,
        feedback=""
    )

    state = SessionState(
        uid=uid,
        session_id=session_id,
        phase="drilling",
        gap_profile=gap_profile,
        running_summary=running_summary,
        rep_history=existing_reps + [placeholder_rep],
        current_scenario=scenario,
        current_gap_labels=gap_labels,
        current_gap_target=manual_gap_override
    )

    score_result = node_score_response(state)
    state = state.model_copy(update=score_result)

    rep_number = len(state.rep_history)
    nudge_pending = rep_number % 5 == 0

    result = {
        "score": score_result["last_score"],
        "feedback": score_result["last_feedback"],
        "clean": score_result["last_score"] >= 8,
        "nudge_pending": nudge_pending,
        "rep_number": rep_number
    }

    # Generate next scenario if no nudge
    if not nudge_pending:
        scenario_result = node_generate_scenario(state)
        result["next_scenario"] = scenario_result["next_scenario"]
        result["next_gap_labels"] = scenario_result["current_gap_labels"]

    return result


def handle_reflect(uid: str, session_id: str) -> dict:
    """
    Called when user requests reflection (after nudge or manually).
    Generates narrative and session stats.
    """
    user_data = get_user(uid)
    session_data = get_session(uid, session_id)

    gap_profile = [GapItem(**g) for g in user_data["gap_profile"]]
    running_summary = user_data["running_summary"]
    reps = [Rep(**r) for r in session_data.get("reps", [])]

    state = SessionState(
        uid=uid,
        session_id=session_id,
        phase="reflection",
        gap_profile=gap_profile,
        running_summary=running_summary,
        rep_history=reps,
        reflect_requested=True
    )

    reflection_result = node_generate_reflection(state)

    return {
        "narrative": reflection_result["reflection_narrative"],
        "stats": reflection_result["reflection_stats"]
    }


def handle_continue_after_reflect(uid: str, session_id: str) -> dict:
    """
    Called when user chooses to keep drilling after reflection.
    Generates next scenario from current state.
    """
    user_data = get_user(uid)
    session_data = get_session(uid, session_id)

    gap_profile = [GapItem(**g) for g in user_data["gap_profile"]]
    running_summary = user_data["running_summary"]
    reps = [Rep(**r) for r in session_data.get("reps", [])]

    state = SessionState(
        uid=uid,
        session_id=session_id,
        phase="drilling",
        gap_profile=gap_profile,
        running_summary=running_summary,
        rep_history=reps
    )

    scenario_result = node_generate_scenario(state)

    return {
        "next_scenario": scenario_result["next_scenario"],
        "next_gap_labels": scenario_result["current_gap_labels"]
    }
