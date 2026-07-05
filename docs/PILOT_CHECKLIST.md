# Pilot Acceptance Checklist — M5

Gate for opening a pilot household (§11-M5). Aligns with the M5 acceptance:
governance suite green + the pilot runs one full weekly-summary cycle.

## 0. Pre-flight (staging)

- [ ] `main` CI green: Python job (ruff + mypy + pytest + G1 check + eval
      gate) and console job (lint + build).
- [ ] Governance suite green: `pytest tests/governance` (G1/G2/G4/G5/G6).
- [ ] Staging deployed (`.github/workflows/deploy.yml`) and smoke test
      passed (`python -m infra.scripts.smoke`).
- [ ] All templates approved by Meta for **all four languages** (T0–T4 ×
      zh/en/tl/id); registry consistency check green
      (`test_language_enablement`).
- [ ] Alert thresholds finalized (`infra/observability/alerts.yaml`):
      template send-success-rate min 0.90 (60m); phone-number quality
      RED/FLAGGED → page; tier downgrade → warn.

## 1. Onboard the household

- [ ] Run `python -m infra.scripts.onboard_space --owner-wa-id … \
      --helper-wa-id … --canonical-language zh --language-set zh,en,<hl> \
      --helper-language <hl>` (or `--interactive`).
- [ ] Owner sends first WhatsApp message → bound (ACTIVE), PDPA disclosure
      received in their language, consent recorded (`query_member_consent`).
- [ ] Helper sends first WhatsApp message → same.
- [ ] Import the household's standards via the console import wizard;
      review + batch-publish. Published entries get machine-draft
      translations + the helper's consensus rows.

## 2. F5 — training pack

- [ ] `POST /episodes/{id}/onboarding` → plan created, consensus
      initialized `uninformed`.
- [ ] `POST /episodes/{id}/onboarding/advance` per due day → helper
      receives per-entry understanding-confirmation tasks.
- [ ] Helper confirms each → `GET /episodes/{id}/onboarding` progress
      shows all `understood`.

## 3. F1 — owner-initiated (one full round)

- [ ] Owner sends shorthand (voice or text) → draft returned (bilingual,
      referencing FKB) with send/modify/cancel buttons.
- [ ] Confirm → helper receives the delivered message in their language
      (+ TTS audio) and an understanding-confirmation task.
- [ ] Cancel a draft once → verify no trace (G4).

## 4. F2 — helper-initiated (one full round)

- [ ] Helper sends a voice message → transcript returned in their language
      for confirmation → confirm.
- [ ] Owner receives the translated message (+ cultural note if any).

## 5. Weekly summary cycle (the M5 bar)

- [ ] Let the pilot run through to a Sunday; the cron drafts the weekly
      summary; owner confirms it (console → 总结与导出).
- [ ] (Month-end) monthly summary drafted → confirmed → export PDF →
      delivered to both parties (T3 + document) → downloadable from the
      console. Verify zh/en/tl/id render in the PDF.

## 6. Governance & PDPA spot-checks

- [ ] No supervision object anywhere (no clock-in/location/score/fine/
      work-hour surface) — G1 by construction.
- [ ] A member-deletion dry run (`run_delete_member_data` on a test member)
      clears media/embeddings/consensus and redacts PII.

## Sign-off

- [ ] Governance suite green **and** one full weekly-summary cycle
      completed with owner confirmation → **M5 accepted**.
