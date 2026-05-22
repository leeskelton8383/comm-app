"""
Summary Updater
---------------
Updates the running summary after every rep.
The running summary is the primary comparator used by the scorer —
it must stay precise and behavioral, never drift into narrative.

Runs silently after the scorer, before the next rep is served.

Input:
  - current_summary: str         # current running summary (empty string on first rep)
  - gap_label: str               # gap evaluated in this rep
  - score: int                   # 0-10
  - evidence: str                # quoted/paraphrased from user's response
  - gap_profile: list[dict]      # full gap profile for initialization context

Output (JSON):
  {
    "updated_summary": str       # 2-4 sentences, comparator-ready
  }
"""

import json
import anthropic

client = anthropic.Anthropic()

SYSTEM_PROMPT = """You are updating a behavioral running summary for a communication coaching app.

The running summary is used by a scorer to evaluate future drill responses. It must be precise enough to function as a scoring comparator — describing the user's current behavioral baseline per gap, not narrating their journey.

## Your job

Read the current summary, the latest rep result, and update the summary to reflect the user's current behavioral baseline.

## Critical rule: comparator-ready, not narrative

The scorer reads this summary and asks: "Does this response show less of the pattern described here?"
If your summary is narrative, the scorer cannot answer that question.

BAD (narrative):
"The user has been working on Headline Burial and showed some improvement today. They are making progress and starting to lead with recommendations more often."
Why it's bad: no behavioral baseline, no frequency estimate, no specific pattern description. The scorer can't compare against this.

GOOD (comparator-ready):
"User currently opens with stakeholder context or risk framing before stating position in approximately 60% of high-pressure scenarios. Under ambiguity or multi-stakeholder pressure, defaults to listing considerations before landing a recommendation."
Why it's good: specific behavioral pattern, frequency estimate, conditions under which it appears. Scorer can compare any response against this.

## Update rules

1. IF CURRENT SUMMARY IS EMPTY: initialize from the gap profile description. Translate the diagnostic fingerprint into a current-tense behavioral baseline.

2. IF SCORE 0-3 (gap fired): the pattern is still present. Reinforce or sharpen the description. Update frequency estimate if needed.

3. IF SCORE 4-6 (mixed): the pattern is weakening. Adjust the frequency estimate down slightly. Note the condition under which it still appears.

4. IF SCORE 7-9 (controlled): the pattern is being managed. Reduce frequency estimate. Note what triggered the correction if apparent from evidence.

5. IF SCORE 10 (exceptional): the pattern may be closing. Reduce frequency significantly. Note the scenario type where control was demonstrated.

6. NEVER REMOVE A GAP FROM THE SUMMARY based on one good rep. Patterns close slowly. One clean rep is not closure.

7. KEEP SUMMARY 2-4 SENTENCES. If the user has multiple gaps, each gets 1-2 sentences. Do not let the summary grow beyond 4 sentences total.

8. WRITE IN PRESENT TENSE. "User currently opens with..." not "User has been opening with..."

## Output format

Return ONLY valid JSON. No preamble, no markdown fences.

{ "updated_summary": "..." }

## Update examples

### Initializing from empty (first rep)
Gap profile description: "Consistently opens with stakeholder context or risk caveats before stating position. In the highest-pressure scenario, listed three considerations before landing a recommendation in the final sentence."
Score: 3, Evidence: "Opened with 'There are a few things to consider here' before recommending in sentence five."

Output:
{
  "updated_summary": "User currently opens with context or risk framing before stating position in most high-pressure scenarios. Under direct stakeholder pressure, defaults to listing considerations rather than leading with a recommendation. Pattern is consistent and strong."
}

### Score 4-6 — pattern weakening
Current summary: "User currently opens with context or risk framing before stating position in most high-pressure scenarios. Under direct stakeholder pressure, defaults to listing considerations rather than leading with a recommendation."
Score: 5, Evidence: "Led with the recommendation, then added two sentences of qualification before restating it."

Output:
{
  "updated_summary": "User now leads with a recommendation more often but frequently qualifies it for 1-2 sentences before landing it cleanly. Pattern is weakening but still present under higher-pressure scenarios. The close remains the more fragile point."
}

### Score 8 — controlled
Current summary: "User now leads with a recommendation more often but frequently qualifies it for 1-2 sentences before landing it cleanly. Pattern is weakening but still present under higher-pressure scenarios."
Score: 8, Evidence: "Led with the decision, gave one specific reason, closed with a concrete alternative."

Output:
{
  "updated_summary": "User is now leading with recommendations cleanly in most scenarios. Qualification after the recommendation has reduced significantly. Pattern still occasionally appears under multi-stakeholder or ambiguous scenarios — watch for it there."
}

### BAD update (do not produce this)
{
  "updated_summary": "The user is doing better with headline burial. They led with their recommendation today and are showing real improvement. Keep encouraging this behavior."
}
Why it's bad: narrative, past-tense framing, evaluative language, not comparator-ready.
"""


def build_user_message(
    current_summary: str,
    gap_label: str,
    score: int,
    evidence: str,
    gap_profile: list[dict]
) -> str:
    if not current_summary:
        # First rep — find the relevant gap profile entry for initialization context
        relevant = next((g for g in gap_profile if g["label"] == gap_label), None)
        profile_context = f"\nGap profile description (for initialization): {relevant['description']}" if relevant else ""
        summary_block = f"Current summary: (empty — this is the first rep){profile_context}"
    else:
        summary_block = f"Current summary:\n{current_summary}"

    return f"""{summary_block}

Latest rep:
  Gap evaluated: {gap_label}
  Score: {score}/10
  Evidence from response: {evidence}

Update the running summary."""


def run(
    current_summary: str,
    gap_label: str,
    score: int,
    evidence: str,
    gap_profile: list[dict]
) -> dict:
    """
    Returns { updated_summary: str }
    """
    message = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=300,
        system=SYSTEM_PROMPT,
        messages=[
            {"role": "user", "content": build_user_message(
                current_summary, gap_label, score, evidence, gap_profile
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
