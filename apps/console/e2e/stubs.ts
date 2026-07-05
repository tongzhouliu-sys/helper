import type { Page } from "@playwright/test";

/** Seed a console session (owner) and stub the auth surface so the app renders
 * without a live backend. */
export async function authenticateAsOwner(page: Page): Promise<void> {
  await page.addInitScript(() => {
    window.localStorage.setItem("household_console_token", "e2e-token");
  });
}

/** A one-shot SSE body: EventSource dispatches these events, then the
 * connection closes (the SseClient reconnects on backoff — harmless here). */
export function sseBody(events: Array<{ id: string; type: string; ref_id: string }>): string {
  return (
    events
      .map(
        (e) =>
          `id: ${e.id}\nevent: ${e.type}\ndata: ${JSON.stringify({ ...e, ts: "2026-07-05T00:00:00Z" })}\n\n`,
      )
      .join("") + ": done\n\n"
  );
}
