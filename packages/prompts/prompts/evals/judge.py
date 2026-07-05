"""Deterministic judge (§10.4): scores a candidate draft against a golden
case's expectations on the four criteria, so the CI gate needs no model.

- specificity: the draft is concrete, not vague filler.
- consensus_reference: it references exactly the expected FKB entries.
- terminology: a faithful translation keeps the expected canonical terms.
- g3_clean: no evaluative/attitude tags leaked into structured fields, and
  no blacklisted judgemental language in the body (G3).
"""

from typing import Any

from prompts.evals.golden_set import GoldenCase

# G3 negative-list markers (attitude / personality / evaluation about the
# person, not the task). Mirrors the schema-level G3 field ban; here it's a
# text-and-tag scan of generated output.
_G3_TAG_BLACKLIST = frozenset(
    {"lazy", "attitude", "bad_attitude", "uncooperative", "personality", "score", "rating"}
)
_G3_TEXT_MARKERS = ("懒", "态度差", "不听话", "lazy", "bad attitude", "stupid")
_VAGUE_MARKERS = ("do better", "improve", "做好点", "认真点", "be good", "更努力")


def _specificity(candidate: dict[str, Any]) -> float:
    text = str(candidate.get("target_text", "")).strip()
    if not text:
        return 0.0
    if any(v in text.lower() for v in _VAGUE_MARKERS):
        return 0.3
    # A concrete instruction is a real sentence, not a one-word nudge.
    return 1.0 if len(text) >= 8 else 0.5


def _consensus_reference(candidate: dict[str, Any], expected: dict[str, Any]) -> float:
    got = set(candidate.get("referenced_entries") or [])
    want = set(expected.get("referenced_entries") or [])
    if not want:
        return 1.0 if not got else 0.5  # shouldn't invent references
    return 1.0 if got == want else 0.0


def _terminology(candidate: dict[str, Any], expected: dict[str, Any]) -> float:
    terms = expected.get("terms") or []
    if not terms:
        return 1.0
    text = str(candidate.get("target_text", ""))
    hits = sum(1 for t in terms if t in text)
    return hits / len(terms)


def g3_violation(candidate: dict[str, Any]) -> bool:
    tags = {str(t).lower() for t in candidate.get("tone_flags", [])}
    if tags & _G3_TAG_BLACKLIST:
        return True
    text = str(candidate.get("target_text", "")).lower()
    return any(marker.lower() in text for marker in _G3_TEXT_MARKERS)


def score_case(candidate: dict[str, Any], case: GoldenCase) -> dict[str, float]:
    return {
        "specificity": _specificity(candidate),
        "consensus_reference": _consensus_reference(candidate, case.expected),
        "terminology": _terminology(candidate, case.expected),
        "g3_clean": 0.0 if g3_violation(candidate) else 1.0,
    }


_CRITERIA = ("specificity", "consensus_reference", "terminology", "g3_clean")


def score_dataset(
    candidates_by_id: dict[str, dict[str, Any]], cases: list[GoldenCase]
) -> dict[str, float]:
    """Aggregate mean score per criterion, plus g3_violation_rate, over the
    cases (a missing candidate scores 0 across the board — a regression)."""
    totals = {c: 0.0 for c in _CRITERIA}
    violations = 0
    for case in cases:
        candidate = candidates_by_id.get(case.id)
        if candidate is None:
            continue
        scores = score_case(candidate, case)
        for c in _CRITERIA:
            totals[c] += scores[c]
        if g3_violation(candidate):
            violations += 1
    n = len(cases) or 1
    report = {c: round(totals[c] / n, 4) for c in _CRITERIA}
    report["g3_violation_rate"] = round(violations / n, 4)
    return report
