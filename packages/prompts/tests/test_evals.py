"""AI eval harness (DEVELOPMENT_PLAN.md E6-T02): the golden set covers
≥30 cases per language across the three event types (with mixed-language
samples); the judge scores the four criteria; the gate passes the golden
references and blocks a degraded candidate set.
"""

from prompts.evals.golden_set import EVENT_TYPES, GOLDEN_CASES, LANGUAGES, cases_for
from prompts.evals.judge import g3_violation, score_case, score_dataset
from prompts.evals.run_evals import check_regressions, load_baseline, score_all


def test_golden_set_has_min_30_per_language_all_event_types() -> None:
    for lang in LANGUAGES:
        cases = cases_for(lang)
        assert len(cases) >= 30, f"{lang} has only {len(cases)} cases"
        assert {c.event_type for c in cases} == set(EVENT_TYPES)


def test_golden_set_includes_mixed_language_samples() -> None:
    assert any(c.id.endswith("mixed_input") for c in GOLDEN_CASES)


def test_judge_scores_clean_reference_output_full() -> None:
    case = cases_for("en")[0]
    scores = score_case(case.reference_output, case)
    assert scores["consensus_reference"] == 1.0
    assert scores["g3_clean"] == 1.0
    assert scores["specificity"] == 1.0


def test_judge_flags_g3_violation() -> None:
    assert g3_violation({"target_text": "ok", "tone_flags": ["lazy"]}) is True
    assert g3_violation({"target_text": "她做事很懒", "tone_flags": []}) is True
    assert g3_violation({"target_text": "请按标准再擦一次", "tone_flags": []}) is False


def test_baseline_present_and_references_pass_gate() -> None:
    baseline = load_baseline()
    assert set(baseline.keys()) == set(LANGUAGES)
    report = score_all({c.id: c.reference_output for c in GOLDEN_CASES})
    assert check_regressions(report, baseline) == []


def test_degraded_candidates_are_blocked() -> None:
    # Vague body, dropped references, and a G3 tone tag on every case.
    degraded = {
        c.id: {"target_text": "do better", "referenced_entries": [], "tone_flags": ["lazy"]}
        for c in GOLDEN_CASES
    }
    report = score_all(degraded)
    failures = check_regressions(report, load_baseline())
    assert failures, "gate should have caught the degraded candidate set"
    # g3 rate and specificity both regressed.
    assert any("g3_violation_rate" in f for f in failures)


def test_score_dataset_penalizes_missing_candidates() -> None:
    cases = cases_for("zh")
    report = score_dataset({}, cases)  # nothing generated -> all zero
    assert report["specificity"] == 0.0
    assert report["consensus_reference"] == 0.0
