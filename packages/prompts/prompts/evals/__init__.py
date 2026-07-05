"""AI evaluation harness (§10.4, DEVELOPMENT_PLAN.md E6-T02): a per-
language golden set, a deterministic judge scoring the four quality
criteria (specificity, consensus-reference correctness, translation
terminology consistency, G3 violation rate), and a CI gate that blocks a
prompt change whose candidate outputs regress below the persisted
baseline.

The judge is rule-based rather than an LLM-as-judge so it runs in CI
without model access; `run_evals` can be pointed at a candidates file
produced by live generation, or (default) scores the golden reference
outputs to produce/verify the baseline.
"""
