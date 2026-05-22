from firebase_admin import firestore
from google.cloud.firestore_v1 import ArrayUnion, SERVER_TIMESTAMP


def _db():
    return firestore.client()


def get_user(uid: str) -> dict:
    doc = _db().collection("users").document(uid).get()
    if not doc.exists:
        raise ValueError(f"User {uid} does not exist")
    data = doc.to_dict()
    data.setdefault("gap_profile", [])
    data.setdefault("running_summary", "")
    data.setdefault("role_context", None)
    data.setdefault("role_source", None)
    data.setdefault("diagnostic_complete", False)
    data.setdefault("modality", "written")
    data.setdefault("email", "")
    return data


def update_user(uid: str, fields: dict) -> None:
    _db().collection("users").document(uid).set(fields, merge=True)


def create_session(uid: str, session_id: str) -> None:
    _db().collection("users").document(uid).collection("sessions").document(session_id).set({
        "created_at": SERVER_TIMESTAMP,
        "reps": [],
        "narrative": None,
        "best_rep_index": None,
    })


def get_session(uid: str, session_id: str) -> dict:
    doc = _db().collection("users").document(uid).collection("sessions").document(session_id).get()
    if not doc.exists:
        return {"reps": [], "narrative": None}
    data = doc.to_dict()
    data.setdefault("reps", [])
    data.setdefault("narrative", None)
    return data


def append_rep(uid: str, session_id: str, rep: dict) -> None:
    _db().collection("users").document(uid).collection("sessions").document(session_id).update({
        "reps": ArrayUnion([rep])
    })


def update_session_narrative(uid: str, session_id: str, narrative: str) -> None:
    _db().collection("users").document(uid).collection("sessions").document(session_id).update({
        "narrative": narrative
    })
