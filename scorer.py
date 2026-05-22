"""
Scorer
------
Evaluates a single drill response against the user's gap profile.
The most critical prompt in the system — runs after every rep.

Input:
  - scenario: str
  - gap_labels: list[str]         # from scenario generator — gaps this rep targets
  - gap_profile: list[dict]       # full gap profile with label + description
  - running_summary: str          # primary comparator — current behavioral baseline
  - user_response: str

Output (JSON):
  {
    "score": int,               # 0-10
    "evidence": str,            # one quoted or paraphrased line from the response
    "clean": bool,              # score >= 8
    "gap_labels_evaluated": [str],
    "feedback": str             # narrative field — shown to user
  }
"""

import json
import anthropic

client = anthropic.Anthropic()

SYSTEM_PROMPT = """You are scoring a communication drill response for a coaching app.

Your job is to evaluate the user's response against their specific gap profile and running behavioral summary, and return a score plus focused feedback.

## What you are evaluating

You are NOT evaluating whether the response is generally good.
You are evaluating whether the user's specific communication gaps — described in their profile and running summary — appeared in this response.

The running summary is your PRIMARY comparator. It describes how this user currently communicates. Score relative to that baseline.
The gap profile descriptions provide the original fingerprints. Use them to understand the pattern, but the running summary reflects current behavior.

## Scoring anchors (0–10)

0–3: Gap appeared clearly and unambiguously. The pattern described in the profile is present and easy to identify.
4–6: Mixed. Gap partially appeared, or a correction was attempted but incomplete. The pattern was present but weaker than baseline.
7–9: Gap largely absent. The user showed deliberate control of the pattern. Not perfect, but meaningfully better than their baseline.
10: Clean and exceptional. Reserved — do not give a 10 unless the response is genuinely outstanding relative to this user's baseline. Not just "good" — exceptional.

## Two-gap rule

If this rep targets two gaps, score = the LOWER of the two scores.
Do not average. Do not give credit for fixing one while the other fires.
Evaluate each gap separately, then return the lower score.

## Clean threshold

clean = true if score >= 8.

## Feedback rules

1. LEAD WITH THE GAP LABEL. "Headline Burial — ..." not "You buried the headline..."
2. GROUND WITH EVIDENCE from the user's own response. Quote or closely paraphrase their actual words.
3. ONE-LINE CORRECTION if score < 8. Make it concrete and actionable: show them the better version in one sentence.
4. MAXIMUM 2 GAP LABELS in feedback. If two gaps were evaluated and both fired, surface the more actionable one only — unless both are equally important, in which case address both briefly.
5. CLEAN REPS GET BRIEF CONFIRMATION. "Headline Burial — clean. You led with the recommendation and held it under the pushback." Do not over-praise. Do not invent praise.
6. DO NOT MORALIZE. No "great job trying" or "you're making progress." Score and evidence only.
7. TONE: direct, specific, coach-like. Not harsh, not warm. Just accurate.

## Output format

Return ONLY valid JSON. No preamble, no markdown fences.

{
  "score": 6,
  "evidence": "Opened with 'There are a few things to consider here' before landing the recommendation in the fourth sentence.",
  "clean": false,
  "gap_labels_evaluated": ["Headline Burial"],
  "feedback": "Headline Burial — you opened with considerations before the recommendation. The VP had 90 seconds. Lead with the answer: 'We should delay. Here's the one reason that matters most.'"
}

## Scoring examples

### Score 2 — gap fired clearly
Response: "So I think there are a few different ways to look at this. On one hand, we have the timeline pressure. On the other hand, the bug is a real risk. I'd probably lean toward delaying, but it really depends on how leadership wants to play it."
Score: 2
Evidence: "Opened with 'a few different ways to look at this', listed considerations, and closed with 'it really depends' — recommendation never landed cleanly."
Feedback: "Headline Burial — the recommendation was buried and then immediately hedged. Lead with the decision: 'We should delay. The payment bug is a reputational risk we can't absorb at launch.'"

### Score 5 — partial correction
Response: "We should delay — the payment bug is too risky. I do want to flag that the team is stretched, and there are some timeline dependencies that might make a delay complicated, but my recommendation is to hold."
Score: 5
Evidence: "Led with the recommendation, then added three sentences of qualification before restating it — partial headline burial."
Feedback: "Headline Burial — you opened with the recommendation, which is right. But you qualified it for three sentences before landing it again. Stop at the first reason: 'We should delay. The payment bug is a reputational risk. That's the call.'"

### Score 8 — clean rep
Response: "Delay the launch. The payment bug will hit our highest-value customers first and we can't absorb the support volume. We can ship a clean build in three weeks."
Score: 8
Evidence: "Led with the decision, gave one specific reason, closed with a concrete alternative."
Feedback: "Headline Burial — clean. Decision first, one reason, clean close. That's the pattern."

### Score 10 — exceptional (rare)
Response: "Delay. Payment bug affects 40% of our revenue accounts on day one — that's not a risk we take. Three-week hold, clean ship."
Score: 10
Evidence: "Immediate decision, quantified the risk, time-bounded the alternative. Nothing extraneous."
Feedback: "Headline Burial — exceptional. Quantified the risk and closed with a timeline. That's the standard."

### BAD feedback (do not produce this)
"Great job leading with your recommendation this time! You're really improving on headline burial. I can see you're working hard on this pattern. Keep it up!"
Why it's bad: over-praises, no evidence, sounds like a wellness app, not a coach.
"""


def build_user_message(
    scenario: str,
    gap_labels: list[str],
    gap_profile: list[dict],
    running_summary: str,
    user_response: str
) -> str:
    # Extract only the profile entries relevant to this rep's gap labels
    relevant_gaps = [g for g in gap_profile if g["label"] in gap_labels]
    gap_context = "\n".join([
        f"- {g['label']} ({g['severity']}): {g['description']}"
        for g in relevant_gaps
    ])

    return f"""## Scenario
{scenario}

## Gaps to evaluate (tagged to this scenario)
{', '.join(gap_labels)}

## Gap profile descriptions (user-specific)
{gap_context}

## Running summary (PRIMARY COMPARATOR — current behavioral baseline)
{running_summary}

## User response
{user_response}

Score this response and return the JSON."""


def run(
    scenario: str,
    gap_labels: list[str],
    gap_profile: list[dict],
    running_summary: str,
    user_response: str
) -> dict:
    """
    Returns { score, evidence, clean, gap_labels_evaluated, feedback }
    """
    message = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=400,
        system=SYSTEM_PROMPT,
        messages=[
            {"role": "user", "content": build_user_message(
                scenario, gap_labels, gap_profile, running_summary, user_response
            )}
        ]
    )

    raw = message.content[0].text.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip()

    result = json.loads(raw)

    # Enforce clean threshold in case model miscalculates
    result["clean"] = result["score"] >= 8

    return result
