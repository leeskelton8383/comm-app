import os
import json
import uuid
from typing import Optional

from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import firebase_admin
from firebase_admin import credentials, auth, firestore
from google.cloud.firestore_v1 import SERVER_TIMESTAMP
from dotenv import load_dotenv

load_dotenv()

# ── Firebase Admin init (must happen before any firestore_client imports) ─────
_cred_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
if not firebase_admin._apps:
    if _cred_path:
        _cred = credentials.Certificate(_cred_path)
    else:
        _cred = credentials.ApplicationDefault()
    firebase_admin.initialize_app(_cred, {"projectId": os.getenv("FIREBASE_PROJECT_ID")})

# ── Local imports (after Firebase init) ──────────────────────────────────────
from firestore_client import (
    get_user, update_user, create_session, get_session,
    append_rep, update_session_narrative,
)
from orchestrator import (
    handle_diagnostic_complete,
    handle_drill_response,
    handle_reflect,
    handle_continue_after_reflect,
    node_generate_scenario,
    GapItem,
    SessionState,
)
from models import (
    DiagnosticScenarioRequest,
    DiagnosticCompleteRequest,
    DrillRespondRequest,
    SessionReflectRequest,
    SessionContinueRequest,
)
from prompts.diagnostic_scenario_prompt import generate_diagnostic_scenarios

# ── App ───────────────────────────────────────────────────────────────────────
app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:5174",
        "http://localhost:5175",
        ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

security = HTTPBearer()


# ── Auth helpers ──────────────────────────────────────────────────────────────

def verify_token(creds: HTTPAuthorizationCredentials = Depends(security)) -> str:
    try:
        decoded = auth.verify_id_token(creds.credentials)
        return decoded["uid"]
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token")


def _ensure_user_exists(uid: str, email: str) -> None:
    db = firestore.client()
    doc = db.collection("users").document(uid).get()
    if not doc.exists:
        db.collection("users").document(uid).set({
            "email": email,
            "created_at": SERVER_TIMESTAMP,
            "modality": "written",
            "diagnostic_complete": False,
            "gap_profile": [],
            "running_summary": "",
            "role_context": None,
            "role_source": None,
        })


# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/user")
def get_current_user(uid: str = Depends(verify_token)):
    firebase_user = auth.get_user(uid)
    _ensure_user_exists(uid, firebase_user.email)
    try:
        user_data = get_user(uid)
    except ValueError:
        return {
            "uid": uid,
            "email": firebase_user.email,
            "diagnostic_complete": False,
            "gap_profile": None,
            "role_context": None,
            "role_source": None,
        }
    return {
        "uid": uid,
        "email": user_data.get("email", firebase_user.email),
        "diagnostic_complete": user_data.get("diagnostic_complete", False),
        "gap_profile": user_data.get("gap_profile") or None,
        "role_context": user_data.get("role_context"),
        "role_source": user_data.get("role_source"),
    }


@app.post("/api/diagnostic/scenario")
def get_diagnostic_scenario(body: DiagnosticScenarioRequest, uid: str = Depends(verify_token)):
    db = firestore.client()
    user_doc = db.collection("users").document(uid).get()
    user_data = user_doc.to_dict() if user_doc.exists else {}

    cached = user_data.get("diagnostic_scenarios_cache")

    if body.scenario_index == 0 or not cached:
        role_ctx = body.role_context or user_data.get("role_context")
        scenarios = generate_diagnostic_scenarios(role_ctx)
        # Store role_context (if provided) and the scenario cache
        patch: dict = {"diagnostic_scenarios_cache": scenarios}
        if body.role_context:
            patch["role_context_pending"] = body.role_context
        db.collection("users").document(uid).set(patch, merge=True)
    else:
        scenarios = cached

    total = len(scenarios)
    if body.scenario_index >= total:
        raise HTTPException(status_code=400, detail="scenario_index out of range")

    return {
        "scenario": scenarios[body.scenario_index],
        "scenario_index": body.scenario_index,
        "total": total,
    }


@app.post("/api/diagnostic/complete")
def complete_diagnostic(body: DiagnosticCompleteRequest, uid: str = Depends(verify_token)):
    result = handle_diagnostic_complete(
        uid=uid,
        diagnostic_scenarios=body.diagnostic_scenarios,
        diagnostic_responses=body.diagnostic_responses,
        role_context=body.role_context,
    )
    # Clear the scenario cache
    firestore.client().collection("users").document(uid).update({
        "diagnostic_scenarios_cache": firestore.DELETE_FIELD,
        "role_context_pending": firestore.DELETE_FIELD,
    })
    return result


@app.post("/api/drill/respond")
def drill_respond(body: DrillRespondRequest, uid: str = Depends(verify_token)):
    return handle_drill_response(
        uid=uid,
        session_id=body.session_id,
        scenario=body.scenario,
        gap_labels=body.gap_labels,
        user_response=body.user_response,
        manual_gap_override=body.manual_gap_override,
    )


@app.post("/api/session/reflect")
def session_reflect(body: SessionReflectRequest, uid: str = Depends(verify_token)):
    return handle_reflect(uid=uid, session_id=body.session_id)


@app.post("/api/session/continue")
def session_continue(body: SessionContinueRequest, uid: str = Depends(verify_token)):
    return handle_continue_after_reflect(uid=uid, session_id=body.session_id)


@app.post("/api/session/new")
def new_session(uid: str = Depends(verify_token)):
    """Start a fresh drill session for a returning user (diagnostic already complete)."""
    session_id = str(uuid.uuid4())
    create_session(uid, session_id)
    # Reuse handle_continue_after_reflect — it just generates a scenario from current state
    result = handle_continue_after_reflect(uid=uid, session_id=session_id)
    return {
        "session_id": session_id,
        "next_scenario": result["next_scenario"],
        "next_gap_labels": result["next_gap_labels"],
    }


@app.get("/api/dashboard")
def dashboard(uid: str = Depends(verify_token)):
    user_data = get_user(uid)
    gap_profile = user_data.get("gap_profile", [])

    db = firestore.client()
    sessions_stream = (
        db.collection("users").document(uid).collection("sessions")
        .order_by("created_at")
        .stream()
    )
    sessions = []
    for doc in sessions_stream:
        data = doc.to_dict()
        sessions.append({
            "session_id": doc.id,
            "created_at": data.get("created_at"),
            "reps": data.get("reps", []),
            "narrative": data.get("narrative"),
        })

    # Trend: current session vs previous session, per gap label
    trend: dict = {}
    if len(sessions) >= 2:
        cur = sessions[-1]["reps"]
        prev = sessions[-2]["reps"]
        for gap in gap_profile:
            label = gap["label"]
            cur_scores = [r["score"] for r in cur if label in r.get("gap_labels", [])]
            prev_scores = [r["score"] for r in prev if label in r.get("gap_labels", [])]
            if cur_scores and prev_scores:
                delta = round(
                    sum(cur_scores) / len(cur_scores) - sum(prev_scores) / len(prev_scores), 2
                )
                trend[label] = {
                    "direction": "up" if delta > 0.5 else "down" if delta < -0.5 else "flat",
                    "delta": delta,
                }

    return {"gap_profile": gap_profile, "sessions": sessions, "trend": trend}


@app.get("/api/export")
def export_summary(uid: str = Depends(verify_token)):
    user_data = get_user(uid)
    gap_profile = user_data.get("gap_profile", [])
    running_summary = user_data.get("running_summary", "")

    db = firestore.client()
    sessions_stream = (
        db.collection("users").document(uid).collection("sessions")
        .order_by("created_at")
        .stream()
    )
    sessions = [doc.to_dict() for doc in sessions_stream]

    total_reps = sum(len(s.get("reps", [])) for s in sessions)
    total_clean = sum(
        sum(1 for r in s.get("reps", []) if r.get("clean")) for s in sessions
    )

    lines = [
        "# Communication Practice Summary",
        "",
        f"**Total sessions:** {len(sessions)}",
        f"**Total reps:** {total_reps}",
        f"**Clean reps:** {total_clean}",
        "",
        "## Gap Profile",
        "",
    ]
    for g in gap_profile:
        lines += [f"### {g['label']} ({g['severity']})", g["description"], ""]

    lines += ["## Current Behavioral Baseline", "", running_summary, "", "## Session History", ""]
    for i, s in enumerate(sessions, 1):
        reps = s.get("reps", [])
        narrative = s.get("narrative", "")
        lines.append(f"### Session {i}")
        if narrative:
            lines.append(narrative)
        lines.append(f"Reps: {len(reps)}, Clean: {sum(1 for r in reps if r.get('clean'))}")
        lines.append("")

    return {"markdown": "\n".join(lines)}
