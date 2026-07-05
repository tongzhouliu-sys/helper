"""Eval gate CLI (§10.4, DEVELOPMENT_PLAN.md E6-T02): score a candidate
set against the golden expectations and fail (exit 1) if any language's
aggregate regresses below the persisted baseline thresholds. CI runs this
whenever packages/prompts changes, so a quality-degrading prompt edit is
blocked.

    python -m prompts.evals.run_evals            # score golden references
    python -m prompts.evals.run_evals cand.json  # score live-generated set

`cand.json` maps golden case id -> candidate output dict. Missing ids
score zero (a regression). With no argument the golden reference outputs
are scored, which is how the baseline is produced/verified.
"""

import json
import sys
from pathlib import Path
from typing import Any

from prompts.evals.golden_set import LANGUAGES, cases_for
from prompts.evals.judge import score_dataset

BASELINE_PATH = Path(__file__).parent / "baseline.json"
#: A criterion may dip at most this far below baseline before it's a gate
#: failure (small tolerance for benign wording changes).
TOLERANCE = 0.05
#: g3_violation_rate must never exceed the baseline at all.
_LOWER_IS_BETTER = ("g3_violation_rate",)


def _reference_candidates() -> dict[str, dict[str, Any]]:
    from prompts.evals.golden_set import GOLDEN_CASES

    return {c.id: c.reference_output for c in GOLDEN_CASES}


def score_all(candidates: dict[str, dict[str, Any]]) -> dict[str, dict[str, float]]:
    return {lang: score_dataset(candidates, cases_for(lang)) for lang in LANGUAGES}


def load_baseline() -> dict[str, dict[str, float]]:
    data: dict[str, dict[str, float]] = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
    return data


def check_regressions(
    report: dict[str, dict[str, float]], baseline: dict[str, dict[str, float]]
) -> list[str]:
    failures: list[str] = []
    for lang, scores in report.items():
        base = baseline.get(lang, {})
        for criterion, value in scores.items():
            base_value = base.get(criterion)
            if base_value is None:
                continue
            if criterion in _LOWER_IS_BETTER:
                if value > base_value + 1e-9:
                    failures.append(f"{lang}.{criterion} {value} > baseline {base_value}")
            elif value < base_value - TOLERANCE:
                failures.append(f"{lang}.{criterion} {value} < baseline {base_value} - {TOLERANCE}")
    return failures


def main(argv: list[str]) -> int:
    if len(argv) > 1:
        candidates = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    else:
        candidates = _reference_candidates()

    report = score_all(candidates)
    print(json.dumps(report, ensure_ascii=False, indent=2))

    if not BASELINE_PATH.is_file():
        print(f"no baseline at {BASELINE_PATH}; writing it from this run", file=sys.stderr)
        BASELINE_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        return 0

    failures = check_regressions(report, load_baseline())
    if failures:
        print("EVAL GATE FAILED — quality regression:", file=sys.stderr)
        for f in failures:
            print(f"  - {f}", file=sys.stderr)
        return 1
    print("eval gate passed", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
