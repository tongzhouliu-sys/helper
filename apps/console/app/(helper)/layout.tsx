"use client";

import type { ReactNode } from "react";

/** Employee PWA shell — mobile-first (V1.1 §6.3, E8-T01). Six nav items and
 * the pages land in E8-T05–T07. */
export default function HelperLayout({ children }: { children: ReactNode }) {
  return (
    <div style={{ maxWidth: 480, margin: "0 auto", minHeight: "100vh", padding: 16 }}>
      {children}
    </div>
  );
}
