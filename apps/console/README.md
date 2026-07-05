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
- `app/audit/page.tsx` — the first fully-built page (E4-T06); the other
  six are nav-skeleton placeholders pending their own tasks (E4-T07,
  E4-T08, E5-T06).
