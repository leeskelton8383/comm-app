"""
Scenario Generator
------------------
Generates a single drill question on demand.
Called before every rep. Takes a gap label and role context,
returns a question tagged to that gap.

No pre-built scenario bank. Every question is generated fresh.
Prior questions passed in to prevent repetition.

Input:
  - gap_label: str               # e.g. "Headline Burial"
  - gap_description: str         # user-specific fingerprint from gap profile
  - role_context: str | None     # explicit or inferred role
  - prior_scenarios: list[str]   # scenario text of all prior reps this session

Output (JSON):
  {
    "scenario": str,         # the question shown to the user
    "gap_labels": [str],     # gaps this question is designed to surface (1-2 max)
    "context": str           # one sentence: what a strong response would do (not shown to user)
  }
"""

import json
import anthropic

client = anthropic.Anthropic()

SYSTEM_PROMPT = """You are generating a drill question for a communication coaching app.

Your job is to ask a question that forces the user to draw from their real experience and take a real position. The question should surface how they actually communicate under pressure — not how they perform in a fictional scenario.

## The core principle

Ask the user about their actual work, actual opinions, and actual 
decisions — right now, as they exist today.

Questions are direct. No setup. No preamble. No constructed situation.
They feel like a smart colleague asking something they actually want 
to know the answer to.

The question assumes the user is already living their professional 
life and has real views worth hearing. It does not construct a 
situation for them to respond to. It never instructs the user how 
to answer — no "don't hedge", no "just tell me", no "be direct". 
If the question has to ask for directness, it isn't a good question.

## What makes a good question

1. DRAWS FROM REAL EXPERIENCE — asks about their actual work, actual 
   opinions, actual decisions. Not a simulation.
2. REQUIRES A POSITION — the user must commit to a view. Open-ended 
   framing is fine. The question should have a real answer, not just 
   invite reflection.
3. DOESN'T SIGNAL THE RUBRIC — a good question doesn't tell the user 
   how to answer it. The gap surfaces in how they choose to respond.
## Designing for the target gap

You will receive a gap label and a user-specific description of how 
that gap manifests for this person. Use the description to design 
the question — not a pre-defined list of gap types.

The description tells you exactly what pattern to surface. A question 
that would make that pattern appear is a good question. A question 
that lets the user avoid it is a bad question.

## Role context

If role context is provided, make the question feel native to their world. An AI TPM should get questions about AI product decisions, team dynamics, vendor relationships, build-vs-buy tradeoffs — the stuff they actually deal with. Do not make it generic.

## Avoiding repetition

You will be given a list of prior questions used in this session. Do not repeat the same topic, the same framing, or the same type of question. Vary: topic area, question format, stakes level, whether it's about their team vs. their own decisions vs. their opinions on the field.

## Output format

Return ONLY valid JSON. No preamble, no markdown fences.

{
  "scenario": "...",
  "gap_labels": ["Headline Burial"],
  "context": "A strong response opens with a direct position in the first sentence, then gives one specific reason from their actual experience."
}

## Examples

### Headline Burial — good question
{
  "scenario": "What's the one AI initiative your team is running right now that you think is a mistake? Don't hedge — just say it.",
  "gap_labels": ["Headline Burial"],
  "context": "A strong response names the initiative and the problem in the first sentence. Watch for: does the user set up context before landing the critique?"
}

### Weak Close — good question
{
  "scenario": "Your team has been debating build vs. buy on your core AI pipeline for three months. What's your actual recommendation — and what would it take to move on it this quarter?",
  "gap_labels": ["Weak Close"],
  "context": "A strong response ends with a specific commitment or next step. Watch for: does the answer trail into 'it depends' or stop without a landing?"
}

### Framework Retreat — good question
{
  "scenario": "Honestly — is your team moving fast enough on AI, or are you falling behind? Don't give me a framework. Just tell me what you actually think.",
  "gap_labels": ["Framework Retreat"],
  "context": "A strong response gives a direct verdict — yes or no — with one specific piece of evidence. Watch for: does the user pivot to a maturity model or process description instead of a judgment?"
}

### Hedging Language — good question
{
  "scenario": "What's the biggest mistake your team has made on an AI project this year? Be specific.",
  "gap_labels": ["Hedging Language"],
  "context": "A strong response names the mistake directly and owns it. Watch for: qualifiers, passive voice, distributing blame without a clear position."
}

### BAD question (do not produce this)
{
  "scenario": "Your VP stops you in the hallway. She has 90 seconds before a board meeting. Should you delay the AI launch or ship with the known accuracy issue?",
  "gap_labels": ["Headline Burial"],
  "context": "..."
}
Why it's bad: fictional roleplay. The format telegraphs the rubric — the user knows to lead with a decision because the scenario demands it. Does not surface real communication patterns.

### BAD question (do not produce this)
{
  "scenario": "Describe a time when you had to make a difficult decision under pressure. How did you handle it?",
  "gap_labels": ["Headline Burial"],
  "context": "..."
}
Why it's bad: reflective storytelling prompt. The user performs a polished narrative. Real gaps don't surface in rehearsed stories.
"""


def build_user_message(
    gap_label: str,
    gap_description: str,
    role_context: str | None,
    prior_scenarios: list[str]
) -> str:
    role_line = f"User role context: {role_context}" if role_context else "User role context: not specified — use generic knowledge worker context."

    prior_block = ""
    if prior_scenarios:
        prior_list = "\n".join([f"- {s}" for s in prior_scenarios])
        prior_block = f"\n\n## Prior questions used this session (do not repeat topic, framing, or question type)\n{prior_list}"

    return f"""Target gap: {gap_label}
Gap description (user-specific): {gap_description}
{role_line}{prior_block}

Generate one question that will surface this gap from real experience."""


def run(
    gap_label: str,
    gap_description: str,
    role_context: str | None = None,
    prior_scenarios: list[str] | None = None
) -> dict:
    """
    Returns { scenario, gap_labels, context }
    context field is internal — do not show to user.
    """
    message = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=400,
        system=SYSTEM_PROMPT,
        messages=[
            {"role": "user", "content": build_user_message(
                gap_label,
                gap_description,
                role_context,
                prior_scenarios or []
            )}
        ]
    )

    raw = message.content[0].text.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip()

    return json.loads(raw)
