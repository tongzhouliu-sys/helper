# apps/console

Employer console (§7.2/§7.3): Next.js 14 (App Router) + Refine, talking
to apps/api's Console API over plain `fetch`. Exactly seven pages —
space config, member binding, FKB entries, translation assets, consensus
matrix, summaries/export, audit — no dashboard or chart page (§7.3 P6
boundary).

## Local development

```bash
cp .env.example .env.local   # point NEXT_PUBLIC_API_BASE_URL at apps/api
npm install
npm run dev
```

Requires apps/api running locally (see repo root README) so `/auth/otp`
and `/auth/verify` have something to talk to.

## Structure

- `lib/api-client.ts` — fetch wrapper; carries the bearer session token
  from `localStorage` and clears it on a 401.
- `lib/auth-provider.ts` — Refine `AuthProvider`; `login()` is the OTP
  *verify* step only (`/auth/otp` is called directly by the login page,
  since requesting a code isn't itself a login attempt).
- `lib/data-provider.ts` — Refine `DataProvider` mapping resource names
  to Console API paths.
- `app/components/console-shell.tsx` — shared nav + the `<Authenticated>`
  guard every protected page wraps itself in.
- `app/audit/page.tsx` — the first fully-built page (E4-T06).
- `app/fkb-entries/page.tsx` — FKB entry management (E4-T07): list +
  inline edit/publish/revise/retire, gated to the API's status rules.
- `app/fkb-entries/import/page.tsx` — cold-start import wizard (E4-T07):
  upload → poll parse → per-entry review/edit → batch publish. A
  sub-route of FKB entries, not an eighth nav item.
- `app/fkb-translations/page.tsx` — translation assets (E4-T08): per
  entry × language, machine_draft correction in place; a frozen
  translation warns and PATCHes a new version (§5.7).
- `app/consensus/page.tsx` — consensus matrix (E4-T08): entry × helper
  grid, each cell the raw state enum, no chart/aggregate (§7.3).
- `app/summaries/page.tsx` — cycle summaries (E5-T06): list, HITL confirm,
  monthly PDF export + download; hosts the sharing and helper-export
  sub-pages (`summaries/shares`, `summaries/export`) so the nav stays at
  seven items (§7.3).
- `members` and `space` remain nav-skeleton placeholders pending their
  own tasks.
