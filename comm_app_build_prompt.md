# Communication Practice App — Build Prompt

## Read this first

You have been given the following files. Read all of them before writing a single line of code.

| File | What it is |
|---|---|
| `comm_app_build_prompt.md` | This file. The full build specification. |
| `comm_app_user_journeys.docx` | Three user journeys + all product decisions + full architecture rationale. The design intent document. When an implementation choice is ambiguous, the answer is in here. |
| `comm_app_architecture_explainer.docx` | Plain-language explanation of how the orchestrator and agents work together, what each agent receives, how Firestore is written, and how to diagnose failures. Read this before implementing the backend. |
| `orchestrator.py` | The complete LangGraph orchestrator. Drop into `backend/orchestrator.py`. Do not rewrite — wire it. |
| `diagnostic_analyzer.py` | Prompt module 1. Drop into `backend/prompts/`. |
| `scenario_generator.py` | Prompt module 2. Drop into `backend/prompts/`. |
| `scorer.py` | Prompt module 3. Drop into `backend/prompts/`. |
| `summary_updater.py` | Prompt module 4. Drop into `backend/prompts/`. |

The four prompt modules and the orchestrator are complete designed artifacts, not scaffolding. Do not rewrite their system prompts or restructure their logic. Your job is to build the surrounding infrastructure — FastAPI, Firestore client, Firebase Auth, and the React frontend — that makes these files run.

---

## What you are building

A GenAI-powered communication practice app. Users run a diagnostic interview that identifies their top 2–3 communication gaps. The app drills them on those gaps with AI-generated pressured scenarios, scores their responses on a 0–10 scale, and tracks progress over time on a training-log style dashboard.

This is not a demo. It is a real coaching tool built for sustained personal use.

---

## Stack

| Layer | Technology |
|---|---|
| Frontend | React + Vite |
| Backend | Python FastAPI |
| Orchestration | LangGraph — already implemented in `orchestrator.py` |
| LLM | Anthropic SDK — `claude-sonnet-4-20250514` |
| Auth | Firebase Auth — Google sign-in only |
| Database | Firestore |
| Charts | Recharts |

---

## Project structure

```
/
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── Auth.jsx
│   │   │   ├── Setup.jsx
│   │   │   ├── Diagnostic.jsx
│   │   │   ├── Reflection.jsx
│   │   │   ├── Drill.jsx
│   │   │   ├── SessionReflection.jsx
│   │   │   └── Dashboard.jsx
│   │   ├── firebase.js
│   │   └── App.jsx
├── backend/
│   ├── main.py                    # FastAPI app + all routes
│   ├── orchestrator.py            # PROVIDED — do not rewrite
│   ├── firestore_client.py        # YOU build this — see spec below
│   ├── models.py                  # YOU build this — Pydantic models
│   └── prompts/
│       ├── __init__.py
│       ├── diagnostic_analyzer.py # PROVIDED — do not rewrite
│       ├── scenario_generator.py  # PROVIDED — do not rewrite
│       ├── scorer.py              # PROVIDED — do not rewrite
│       └── summary_updater.py     # PROVIDED — do not rewrite
└── .env
```

---

## What you need to build

The provided files implement the AI logic. You need to build everything else:

1. **`firestore_client.py`** — Firestore read/write helpers
2. **`models.py`** — Pydantic models (SessionState, GapItem, Rep already in orchestrator — import from there, don't duplicate)
3. **`main.py`** — FastAPI app with all routes and Firebase auth middleware
4. **Firebase project** — Auth + Firestore + security rules
5. **React frontend** — All seven screens

---

## firestore_client.py — full function contract

The orchestrator calls exactly these six functions. Implement them precisely — the orchestrator depends on their return shapes.

```python
def get_user(uid: str) -> dict:
    """
    Returns the user document from /users/{uid}.
    Must include: email, gap_profile, running_summary, role_context,
    role_source, diagnostic_complete, modality.
    Raises if user does not exist.
    """

def update_user(uid: str, fields: dict) -> None:
    """
    Merges fields into /users/{uid}.
    Used for: gap_profile, running_summary, role_context,
    role_source, diagnostic_complete.
    """

def create_session(uid: str, session_id: str) -> None:
    """
    Creates /users/{uid}/sessions/{session_id} with:
    created_at: server timestamp, reps: [], narrative: None.
    """

def get_session(uid: str, session_id: str) -> dict:
    """
    Returns session document from /users/{uid}/sessions/{session_id}.
    Must include: reps (list), narrative.
    Returns { reps: [], narrative: None } if session exists but is empty.
    """

def append_rep(uid: str, session_id: str, rep: dict) -> None:
    """
    Appends rep dict to reps array on
    /users/{uid}/sessions/{session_id}.
    Uses Firestore arrayUnion or equivalent.
    """

def update_session_narrative(uid: str, session_id: str, narrative: str) -> None:
    """
    Sets narrative field on /users/{uid}/sessions/{session_id}.
    """
```

---

## Firestore data model

```
/users/{uid}
  email: string
  created_at: timestamp
  role_context: string | null       # explicit or inferred
  role_source: "explicit" | "inferred" | null
  modality: "written"
  gap_profile: [
    {
      label: string                 # e.g. "Headline Burial" — treat as a key, never mutate
      description: string           # user-specific behavioral fingerprint
      severity: "primary" | "secondary"
      evidence: [string]
    }
  ]
  running_summary: string           # updated after every rep — primary scoring comparator
  diagnostic_complete: bool

/users/{uid}/sessions/{session_id}
  created_at: timestamp
  narrative: string | null
  best_rep_index: int | null
  reps: [
    {
      rep_number: int
      scenario: string
      gap_labels: [string]
      user_response: string
      score: int                    # 0–10
      evidence: string
      clean: bool                   # score >= 8
      manual_override: bool
      feedback: string
    }
  ]
```

---

## Firebase Auth

- Google sign-in only. No email/password. No other providers.
- Frontend: use `signInWithPopup` with `GoogleAuthProvider`.
- All backend routes require a valid Firebase ID token in the `Authorization: Bearer <token>` header.
- Backend: verify token with `firebase-admin` on every request. Reject with 401 if invalid.
- On first sign-in: create `/users/{uid}` document with email, created_at, modality: "written", diagnostic_complete: false.
- Firestore security rules: users can only read and write their own documents.

```
rules_version = '2';
service cloud.firestore {
  match /databases/{database}/documents {
    match /users/{uid}/{document=**} {
      allow read, write: if request.auth != null && request.auth.uid == uid;
    }
  }
}
```

---

## FastAPI routes — full specification

All routes verify the Firebase ID token before executing. Extract `uid` from the verified token — do not accept `uid` as a user-supplied parameter.

### POST /api/diagnostic/scenario
Returns the next diagnostic scenario. The diagnostic scenarios are generated by the backend, not pre-stored.

```
body: { scenario_index: int }   # 0-based, 0–6
returns: {
  scenario: string,
  scenario_index: int,
  total: int                    # total number of diagnostic scenarios (5–7)
}
```

Implementation: generate diagnostic scenarios using a simple prompt (not one of the four modules) that produces 6 pressured scenarios varied across gap types. Generate all 6 upfront on index 0, cache in session, serve sequentially. No gap feedback during diagnostic.

### POST /api/diagnostic/complete
Called after user submits the final diagnostic response.

```
body: {
  role_context: string | null,
  diagnostic_scenarios: [string],    # all scenario texts
  diagnostic_responses: [string]     # all user responses, parallel array
}
returns: {
  session_id: string,
  gap_profile: [{ label, description, severity }],
  reflection_narrative: string,
  inferred_role: string | null,      # if role was inferred, show it for confirmation
  first_scenario: string,
  first_gap_labels: [string]
}
```

Implementation: calls `orchestrator.handle_diagnostic_complete()` directly.

### POST /api/drill/respond
Called when user submits a drill response.

```
body: {
  session_id: string,
  scenario: string,
  gap_labels: [string],
  user_response: string,
  manual_gap_override: string | null
}
returns: {
  score: int,
  feedback: string,
  clean: bool,
  rep_number: int,
  nudge_pending: bool,
  next_scenario: string | null,      # null if nudge_pending
  next_gap_labels: [string] | null
}
```

Implementation: calls `orchestrator.handle_drill_response()`.

### POST /api/session/reflect
Called when user chooses to stop and reflect.

```
body: { session_id: string }
returns: {
  narrative: string,
  stats: {
    total_reps: int,
    clean_reps: int,
    most_common_gap: string,
    gap_frequency: { [label]: int },
    best_rep: Rep,
    scores_per_rep: [{ rep: int, score: int }]
  }
}
```

Implementation: calls `orchestrator.handle_reflect()`.

### POST /api/session/continue
Called when user chooses to keep drilling after reflection.

```
body: { session_id: string }
returns: {
  next_scenario: string,
  next_gap_labels: [string]
}
```

Implementation: calls `orchestrator.handle_continue_after_reflect()`.

### GET /api/dashboard
Returns all data needed to render the longitudinal dashboard.

```
query: none (uid from token)
returns: {
  gap_profile: [GapItem],
  sessions: [
    {
      session_id: string,
      created_at: timestamp,
      reps: [Rep],
      narrative: string | null
    }
  ],
  trend: {
    [gap_label]: {
      direction: "up" | "down" | "flat",
      delta: float             # avg score this session minus avg score last session
    }
  }
}
```

Trend calculation: for each gap label, calculate the average score across reps where gap_labels includes that label, for the current session and the previous session. Delta = current avg minus prior avg. Direction: up if delta > 0.5, down if delta < -0.5, flat otherwise.

### GET /api/user
Returns current user state for routing on app load.

```
returns: {
  uid: string,
  email: string,
  diagnostic_complete: bool,
  gap_profile: [GapItem] | null,
  role_context: string | null,
  role_source: "explicit" | "inferred" | null
}
```

---

## Diagnostic scenario generation

The diagnostic uses a fifth prompt — not one of the four modules — that generates 6 pressured scenarios varied across gap types. This is simpler than the drill scenario generator because it doesn't target a specific gap; it samples broadly.

Generate all 6 upfront when the user starts the diagnostic. Cache them in the session (Firestore or in-memory for the request lifecycle). Serve sequentially. Do not generate them one at a time.

Prompt spec for diagnostic scenario generation:

```
Generate exactly 6 pressured communication scenarios for a diagnostic interview.

Rules:
- Each scenario must have: a named stakeholder, a time constraint, a decision required
- Cover a range of situations: executive alignment, peer pushback, client pressure,
  ambiguous data, team conflict, prioritization under constraints
- Do not repeat stakeholder types or decision types
- Scenarios should be domain-agnostic — applicable to any knowledge worker
- Return JSON only: { "scenarios": [string, string, string, string, string, string] }
```

Role context: if the user provided a role, append it to the prompt:
`"Lightly flavor the scenarios for someone in this role: {role_context}. Same format, same pressure — just make the context feel native."`

---

## Frontend — screen by screen

### 1. Auth screen
- Google sign-in button only. Centered. Minimal.
- On success: call `GET /api/user` to check state.
- Route: `diagnostic_complete: false` → Setup; `diagnostic_complete: true` → Drill.

### 2. Setup screen (new users only)
- Single optional text field: "Tell me your role and industry if you want more tailored scenarios — or skip it."
- Skip link below the field.
- CTA: "Start diagnostic"
- On submit: store role_context (or null if skipped), call `POST /api/diagnostic/scenario` with `scenario_index: 0`.

### 3. Diagnostic screen
- One scenario at a time. Full width text. No sidebar, no score, no branding clutter.
- Textarea for response. Submit button labeled "Next".
- Progress indicator: "Question 3 of 6" — nothing else.
- On submit: store response locally, call next scenario (index + 1).
- On final response (index === total - 1): call `POST /api/diagnostic/complete` with all scenarios and responses.
- Loading state between final submit and reflection: "Analyzing your responses..." — single line, no animation theater.
- **Critical: no feedback between scenarios. No encouragement, no reaction, no score hint.**

### 4. Reflection screen (post-diagnostic)
- If `inferred_role` is returned: show one-line confirmation above the narrative: "Based on your responses, I'm treating you as [inferred_role]. That's what I'll use to flavor your scenarios — correct me if it's off."
- Narrative paragraph (from `reflection_narrative`).
- Each gap as a block: label in bold, description below it.
- Closing line: "Ready to start drilling? I'll focus your first reps on [gap 1 label] and [gap 2 label]."
- CTA: "Start drilling" — calls the first scenario which was already returned by `/api/diagnostic/complete`.

### 5. Drill screen
- Scenario text at top. Full width. Clear.
- Textarea below. Placeholder: "Respond as you would in the moment."
- Submit button: "Submit"
- Gap selector dropdown (below submit, right-aligned): lists all gap labels from profile. Label: "Drill a specific gap". Default: "Auto (recommended)". Selecting a gap sets `manual_gap_override` on next submit.
- **After submit:**
  - Score badge: large number (0–10), color-coded (red 0–3, amber 4–6, green 7–10)
  - Feedback text below score
  - If `nudge_pending`: replace next scenario with nudge UI — two buttons: "Keep going" and "Stop and reflect"
  - If not nudge: next scenario appears below feedback. "Next rep →" button advances to it.
- Do not clear the prior rep from view when advancing — keep it visible above the new scenario so the user can see the feedback while reading the next scenario.

### 6. Session reflection screen
**Four header stats (row of cards):**
- Reps completed: `total_reps`
- Clean answers: `clean_reps`
- Most common gap: `most_common_gap` label
- Trend vs. last session: ↑ ↓ → based on overall avg score delta, with delta value

**Line chart (Recharts LineChart):**
- X-axis: rep number
- Y-axis: 0–10
- One line. Per-rep scores. Dots at each point — color green if clean (8+), amber otherwise.
- No smoothing. Show the variance.

**Gap frequency bars:**
- One bar per gap label. Width proportional to count. Count shown as number on right.
- Sorted descending by count.
- Label in red if count > total_reps * 0.5 (appeared in more than half of reps).

**Best rep block:**
- Quoted user response (verbatim from `best_rep.user_response`)
- Below quote: "Rep [n] · [scenario name or first 8 words] · [gap_labels joined]"
- This is the only place in the app where unprompted positive feedback appears.

**CTAs:** "Keep drilling" (calls `/api/session/continue`) | "See full progress" (navigates to Dashboard)

### 7. Dashboard screen
**Per-gap trend section:**
- One Recharts LineChart per gap label.
- X-axis: rep number (continuous across all sessions — not reset per session).
- Y-axis: 0–10.
- Session boundaries shown as vertical dashed lines.
- Trend indicator per gap: ↑ ↓ → with delta value, using `/api/dashboard` trend data.

**Early data note:**
- If total reps across all sessions < 10: show above charts — "Scores stabilize after ~10 reps — early variance is normal."

**Plateau detection:**
- Per gap: if avg score in each of the last 4 sessions is within ±0.5 of each other → show inline below that gap's chart: "This gap has been flat for 4 sessions. Try drilling it manually with a different scenario type."

**Regression flag:**
- Per gap: if avg score dropped 1.5+ points vs last session → show inline: "[Label] dipped this session — likely situational. Your overall trend is still positive."

**Export button:**
- "Export summary" → calls a simple endpoint that returns JSON → frontend generates and downloads a formatted text/markdown summary. PDF generation is v2.

---

## Environment variables

```
# backend/.env
ANTHROPIC_API_KEY=
FIREBASE_PROJECT_ID=
GOOGLE_APPLICATION_CREDENTIALS=path/to/serviceAccountKey.json

# frontend/.env
VITE_FIREBASE_API_KEY=
VITE_FIREBASE_AUTH_DOMAIN=
VITE_FIREBASE_PROJECT_ID=
VITE_API_BASE_URL=http://localhost:8000
```

---

## Build order

Follow this exactly. Each step should be working and testable before moving to the next.

**Phase 1 — Infrastructure**
1. Firebase project: enable Auth (Google provider), Firestore, set security rules
2. FastAPI skeleton: `main.py` with health check route, Firebase token verification middleware, CORS for localhost:5173
3. `firestore_client.py`: implement all six functions, test each against a real Firestore instance
4. Drop provided prompt modules into `backend/prompts/`. Verify imports work.
5. Drop `orchestrator.py` into `backend/`. Verify it imports cleanly.

**Phase 2 — Diagnostic flow**
6. `POST /api/diagnostic/scenario` — diagnostic scenario generation prompt + route
7. `POST /api/diagnostic/complete` — wires to `orchestrator.handle_diagnostic_complete()`
8. Diagnostic screen end-to-end: Auth → Setup → Diagnostic → submits to `/api/diagnostic/complete`
9. Reflection screen: renders gap profile + narrative from step 7 response

**Phase 3 — Drill loop**
10. `POST /api/drill/respond` — wires to `orchestrator.handle_drill_response()`
11. Drill screen: renders scenario, submits response, shows feedback + score, advances to next
12. Nudge flow: after rep 5, 10, 15 — nudge UI, "stop and reflect" calls reflect endpoint
13. Manual gap override: dropdown on drill screen, sets `manual_gap_override`

**Phase 4 — Reflection and dashboard**
14. `POST /api/session/reflect` — wires to `orchestrator.handle_reflect()`
15. Session reflection screen: stats, chart, gap frequency, best rep
16. `GET /api/dashboard` — aggregates all session data, trend calculation
17. Dashboard screen: per-gap charts, plateau/regression detection, early data note
18. `POST /api/session/continue` — wires to `orchestrator.handle_continue_after_reflect()`

**Phase 5 — Polish**
19. `GET /api/user` — routing on load
20. Inferred role confirmation on Reflection screen
21. Export summary (markdown download)
22. Loading states and error handling throughout

---

## Isolation tests — run before Phase 3

Before building the drill loop, validate each prompt module in isolation with synthetic data. Details in `comm_app_architecture_explainer.docx` — section "How to test each piece in isolation."

Minimum: run the diagnostic analyzer against 5 synthetic responses and confirm the gap profile descriptions are specific and behavioral, not generic. If they're generic, something is wrong with the prompt execution — do not proceed to the drill loop until this is working correctly.

---

## Non-negotiables

These are design decisions that were made deliberately. Do not override them.

- **No scenario bank.** Scenarios are generated on demand. Never pre-generate and store a library.
- **No gamification.** No levels, streaks, badges, or XP. Reps and scores only.
- **Positive feedback only on clean reps (score 8+), surfaced once at session reflection.** Never mid-drill. Never unprompted.
- **Running summary updated after every rep.** It is the primary scoring comparator. If it is not updated, scoring breaks silently.
- **Gap profile labels are immutable keys.** They appear in gap_profile, rep.gap_labels, dashboard aggregation, and feedback text. Any mutation or inconsistency breaks the dashboard. Treat them as database keys.
- **Scorer receives gap profile + running summary only.** It does not receive the diagnostic transcript or prior rep history. Do not add extra context to the scorer call.
- **All four prompt modules are independent.** No module imports or calls another. The orchestrator routes between them exclusively.
- **No feedback during diagnostic.** The app is silent between diagnostic scenarios. No encouragement, no reaction, no score hint of any kind.
- **The provided prompt modules and orchestrator are not scaffolding.** Do not rewrite their system prompts, restructure their logic, or replace them with simpler implementations. They are the product.
