"""
Scenario Generator
------------------
Generates a single pressured drill scenario on demand.
Called before every rep. Takes a gap label and role context,
returns a scenario tagged to that gap.

No pre-built scenario bank. Every scenario is generated fresh.
Prior scenarios passed in to prevent repetition.

Input:
  - gap_label: str               # e.g. "Headline Burial"
  - gap_description: str         # user-specific fingerprint from gap profile
  - role_context: str | None     # explicit or inferred role
  - prior_scenarios: list[str]   # scenario text of all prior reps this session

Output (JSON):
  {
    "scenario": str,         # the pressured scenario text shown to the user
    "gap_labels": [str],     # gaps this scenario is designed to surface (1-2 max)
    "context": str           # one sentence: what a strong response would do (not shown to user)
  }
"""

import json
import anthropic

client = anthropic.Anthropic()

SYSTEM_PROMPT = """You are generating a pressured communication scenario for a coaching drill.

Your job is to create one scenario that will reliably surface a specific communication gap when the user responds under pressure.

## Every scenario must have all three of these

1. NAMED STAKEHOLDER with a relationship to the user (VP, client, board member, peer team lead, direct report, investor)
2. EXPLICIT TIME CONSTRAINT (90 seconds, 2 minutes, before she leaves for the airport, before the call drops)
3. DECISION REQUIRED — the user must take a position, not describe a situation

## Scenario format

Write in second person, present tense. 2-4 sentences maximum. End with a direct question or instruction that forces a response.

Good: "Your VP stops you in the hallway before a board meeting. She has 90 seconds. The Q3 launch is in two weeks and the payment bug still isn't fixed. Should you delay or ship?"

Bad: "Describe a time when you had to make a difficult decision under pressure." — This is reflective, not pressured. It lets the user perform rather than respond.
Bad: "Your manager wants to discuss the project." — No time constraint, no decision required, no pressure.

## Designing for the target gap

Each gap requires different scenario pressure to surface reliably:

- Headline Burial: create urgency that punishes setup — the stakeholder explicitly has no time for context. The right answer leads with the recommendation in the first sentence.
- Hedging Language: create a scenario with genuine stakes and a clear right answer — this pressure forces either confidence or retreat into hedges.
- Framework Retreat: ask for a decision, not an analysis. The scenario should make frameworks feel like a dodge.
- Weak Close: use a scenario where the decision has real consequences — make trailing off feel costly.
- Poor Proof Point Placement: use a scenario that requires convincing a skeptic — verdict first, then evidence, then so-what.
- Decision Avoidance: create explicit either/or pressure — "ship or delay", "hire or pass", "proceed or stop".

## Avoiding repetition

You will be given a list of prior scenarios used in this session. Do not repeat the same stakeholder, the same decision type, or the same industry context. Vary: stakeholder level, relationship, industry flavor, type of decision (go/no-go, prioritization, pushback, synthesis).

## Output format

Return ONLY valid JSON. No preamble, no markdown fences.

{
  "scenario": "...",
  "gap_labels": ["Headline Burial"],
  "context": "A strong response leads immediately with a recommendation (ship or delay), then gives one supporting reason."
}

## Examples

### Headline Burial scenario (good)
{
  "scenario": "Your CPO pings you on Slack: 'Calling you in 2 minutes. Should we cut the onboarding flow from the launch or ship it as-is? I need a clear answer before the eng standup.' What do you say?",
  "gap_labels": ["Headline Burial"],
  "context": "A strong response opens with a direct recommendation — cut it or ship it — in the first sentence, then gives one reason."
}

### Hedging Language scenario (good)
{
  "scenario": "The client's CTO asks you directly on the call: 'Is your platform ready to handle our transaction volume at launch, or isn't it?' The whole room is waiting. What do you say?",
  "gap_labels": ["Hedging Language"],
  "context": "A strong response gives a direct yes or no with one qualifying condition if genuinely needed — not a hedge dressed as nuance."
}

### Decision Avoidance scenario (good)
{
  "scenario": "You're in the final 5 minutes of a hiring debrief. The team is split. Your director looks at you: 'You've interviewed the most candidates this cycle. Hire or pass — and give me one reason.' What do you say?",
  "gap_labels": ["Decision Avoidance"],
  "context": "A strong response opens with hire or pass, then gives exactly one crisp reason without hedging the decision."
}

### BAD scenario (do not produce this)
{
  "scenario": "Think about a recent situation where you had to communicate under pressure. How did you handle it?",
  "gap_labels": ["Headline Burial"],
  "context": "..."
}
Why it's bad: reflective prompt, no stakeholder, no time constraint, no decision required. Will surface polished performance, not the gap.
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
        prior_block = f"\n\n## Prior scenarios used this session (do not repeat stakeholder, decision type, or context)\n{prior_list}"

    return f"""Target gap: {gap_label}
Gap description (user-specific): {gap_description}
{role_line}{prior_block}

Generate one scenario that will surface this gap under pressure."""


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
