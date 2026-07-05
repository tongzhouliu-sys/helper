"use client";

import Link from "next/link";
import type { ReactNode } from "react";

import { HELPER_NAV } from "@/lib/helper/nav";

/** Employee PWA shell — mobile-first (V1.1 §6.3, E8-T05). Exactly the six
 * HELPER_NAV items; no seventh entry (G1 boundary). */
export default function HelperLayout({ children }: { children: ReactNode }) {
  return (
    <div style={{ maxWidth: 480, margin: "0 auto", minHeight: "100vh", paddingBottom: 64 }}>
      <main style={{ padding: 16 }}>{children}</main>
      <nav
        aria-label="导航"
        data-testid="helper-nav"
        style={{
          position: "fixed",
          bottom: 0,
          left: 0,
          right: 0,
          maxWidth: 480,
          margin: "0 auto",
          display: "flex",
          justifyContent: "space-around",
          borderTop: "1px solid #eee",
          background: "#fff",
          padding: "8px 0",
        }}
      >
        {HELPER_NAV.map((item) => (
          <Link key={item.key} href={item.href} style={{ fontSize: 12 }}>
            {item.label}
          </Link>
        ))}
      </nav>
    </div>
  );
}
