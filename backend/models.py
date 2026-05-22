from typing import Optional
from pydantic import BaseModel

# GapItem, Rep, SessionState live in orchestrator — import from there when needed.
# This file holds only API request/response models.


class DiagnosticScenarioRequest(BaseModel):
    scenario_index: int
    role_context: Optional[str] = None


class DiagnosticCompleteRequest(BaseModel):
    role_context: Optional[str] = None
    diagnostic_scenarios: list[str]
    diagnostic_responses: list[str]


class DrillRespondRequest(BaseModel):
    session_id: str
    scenario: str
    gap_labels: list[str]
    user_response: str
    manual_gap_override: Optional[str] = None


class SessionReflectRequest(BaseModel):
    session_id: str


class SessionContinueRequest(BaseModel):
    session_id: str
