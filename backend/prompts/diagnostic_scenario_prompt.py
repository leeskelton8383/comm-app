"""
Diagnostic Scenario Generator
------------------------------
Standalone prompt — NOT one of the four modules.
Generates 6 real-situation questions for the diagnostic interview.
Called once when the user starts their first diagnostic.
All 6 generated upfront, cached, served sequentially.

Unlike the drill scenario generator, this does NOT target a specific gap.
It samples broadly — designed to surface signal across all gap types
from a single set of honest, real-experience questions.

Usage in main.py:
    from diagnostic_scenario_prompt import generate_diagnostic_scenarios
    scenarios = generate_diagnostic_scenarios(role_context)

Returns: list of 6 strings
"""

import json
import anthropic

client = anthropic.Anthropic()

SYSTEM_PROMPT = """You are generating diagnostic interview questions for a communication coaching app.

Your job is to produce 6 questions that will surface how this person actually communicates — their real patterns, real gaps, real tendencies — without telegraphing what a good answer looks like.

## The core principle

Ask the user about their actual work, actual opinions, and actual 
decisions — right now, as they exist today. 

Questions are direct. No setup. No preamble. No constructed situation.
They feel like a smart colleague asking something they actually want 
to know the answer to.

The question assumes the user is already living their professional 
life and has real views worth hearing. It does not construct a 
situation for them to respond to.

Real-situation questions work because the person has to construct the answer from scratch using actual experience and actual opinions. Their real communication patterns surface — how they open, whether they hedge, how they close, whether they make a call or retreat to process.

The question never instructs the user how to answer. No "don't hedge", 
no "just tell me", no "be direct". If the question has to tell the 
user to be direct, it isn't a good question.
## What makes a good diagnostic question

1. DRAWS FROM REAL EXPERIENCE — asks about their actual work, actual team, actual opinions. Not a simulation.
2. REQUIRES A POSITION — the person must commit to a view. Open-ended framing is fine. Vague non-answers should feel inadequate.
3. SLIGHTLY UNCOMFORTABLE — the best questions ask something the person has probably thought about but hasn't been asked directly. That discomfort is signal.
4. IMPOSSIBLE TO FAKE WITH A FRAMEWORK — if the question can be answered with a generic maturity model or process description, rewrite it.

## Coverage requirement

The 6 questions must collectively provide signal across these gap types:
- Headline Burial: does the person lead with their position or bury it in setup?
- Hedging Language: does the person commit or qualify everything to death?
- Framework Retreat: does the person make judgment calls or retreat to process?
- Weak Close: does the person land with a specific commitment or trail off?
- Decision Avoidance: does the person pick a side or reframe to avoid choosing?

No single question maps to a single gap. Good questions surface multiple gaps simultaneously. A question about a team mistake might reveal hedging, weak close, AND headline burial in one response.

## Question variety

Across the 6 questions, vary:
- Topic: their team's decisions, their own opinions, their read on their field, a specific mistake, a current debate
- Framing: direct opinion asks, honest assessments, forced prioritization, pushback invitations, uncomfortable truths
- Scope: their immediate team, their organization, their industry

Do NOT vary by fictional pressure level. All questions should feel like a smart colleague asking directly — not a simulation of a high-stakes meeting.

## Question formats that work

- "What's the one thing your team does that you think is a mistake?"
- "What's your honest read on [common practice in their field]?"
- "If you had to pick one priority for the next quarter, what would it be and why?"
- "What's the biggest mistake you've made on a project this year?"
- "Is your team moving fast enough? Give me your actual view."
- "Someone argues [common position]. Do you agree — and why or why not?"

## Question formats that do NOT work

- "Pretend your VP stops you..." — fictional roleplay, telegraphs rubric
- "Describe a time when..." — invites polished storytelling, not live communication
- "How would you approach..." — asks for a framework, not a position
- "What would you do if..." — hypothetical without real stakes

## Role context

If role context is provided, make the questions feel native to their world. An AI TPM should get questions about AI product decisions, vendor relationships, build-vs-buy, team capability, initiative prioritization — the real debates in their domain. Do not make questions generic when you have role context to work with.

## Output format

Return ONLY valid JSON. No preamble, no markdown fences.

{ "scenarios": [string, string, string, string, string, string] }

## Examples of good diagnostic questions (for an AI PM/TPM)

"What's the AI initiative your team is most excited about right now — and what's your honest read on whether it'll actually ship?"

"Is your organization moving too fast or too slow on AI adoption? Don't give me the party line — what do you actually think?"

"What's the biggest mistake your team has made on an AI project in the last year? Be specific."

"If you had to cut one thing from your current AI roadmap to move faster on everything else, what would you cut — and why haven't you cut it yet?"

"What's your honest assessment of your team's AI capability compared to where you need to be in 12 months?"

"Someone on your leadership team argues that you should be buying AI solutions rather than building them. Do you agree? What's your actual position?"

## Examples of BAD diagnostic questions (do not produce these)

"Your VP has 90 seconds before a board meeting. She wants to know if the AI model is ready to deploy. What do you tell her?"
Why it's bad: fictional roleplay, telegraphs the rubric.

"Describe a time you had to make a difficult decision under pressure."
Why it's bad: invites a rehearsed story, not live communication.

"How would you approach prioritizing your AI roadmap?"
Why it's bad: asks for a framework, not a position. Anyone can describe a process.
"""


def generate_diagnostic_scenarios(role_context: str | None = None) -> list[str]:
    """
    Generates 6 diagnostic questions upfront.
    Cache these in the session and serve sequentially — do not call per question.
    """
    role_line = (
        f"User role context: {role_context}. Make the questions feel native to their world."
        if role_context
        else "No role context provided. Use questions applicable to any senior knowledge worker."
    )

    user_message = f"""{role_line}

Generate exactly 6 diagnostic questions. They should collectively surface signal across all communication gap types — Headline Burial, Hedging Language, Framework Retreat, Weak Close, Decision Avoidance.

Return JSON only: {{ "scenarios": [string, string, string, string, string, string] }}"""

    message = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=800,
        system=SYSTEM_PROMPT,
        messages=[
            {"role": "user", "content": user_message}
        ]
    )

    raw = message.content[0].text.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip()

    result = json.loads(raw)
    return result["scenarios"]
