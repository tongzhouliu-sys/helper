"use client";

import { Authenticated } from "@refinedev/core";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { clearToken } from "@/lib/api-client";

const NAV_ITEMS = [
  { href: "/space", label: "空间配置" },
  { href: "/members", label: "成员绑定" },
  { href: "/fkb-entries", label: "FKB 条目管理" },
  { href: "/fkb-translations", label: "译文资产" },
  { href: "/consensus", label: "共识状态矩阵" },
  { href: "/summaries", label: "总结与导出" },
  { href: "/audit", label: "审计日志" },
];

/** Every protected page (all seven — §7.3's exact boundary, no more, no
 * fewer) wraps its content in this shell: the nav skeleton plus the
 * Refine <Authenticated> guard, redirecting to /login on a failed
 * check rather than rendering anything protected.
 */
export function ConsoleShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();

  return (
    <Authenticated key="console-shell" redirectOnFail="/login">
      <div style={{ display: "flex", minHeight: "100vh" }}>
        <nav
          style={{
            width: 220,
            borderRight: "1px solid #ddd",
            padding: "1rem",
          }}
        >
          <p style={{ fontWeight: 600, marginBottom: "1rem" }}>控制台</p>
          <ul style={{ listStyle: "none", padding: 0, margin: 0 }}>
            {NAV_ITEMS.map((item) => (
              <li key={item.href} style={{ marginBottom: "0.5rem" }}>
                <Link
                  href={item.href}
                  style={{
                    fontWeight: pathname === item.href ? 700 : 400,
                  }}
                >
                  {item.label}
                </Link>
              </li>
            ))}
          </ul>
          <button
            onClick={() => {
              clearToken();
              window.location.href = "/login";
            }}
            style={{ marginTop: "2rem" }}
          >
            退出登录
          </button>
        </nav>
        <main style={{ flex: 1, padding: "1.5rem" }}>{children}</main>
      </div>
    </Authenticated>
  );
}
