"use client";

import { useEffect } from "react";

/** Registers the PWA service worker shell (E8-T01). Push subscription and
 * the authorization UI are E8-T08. */
export function RegisterServiceWorker() {
  useEffect(() => {
    if (typeof navigator !== "undefined" && "serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch(() => {
        /* registration is best-effort; the app works without it */
      });
    }
  }, []);
  return null;
}
