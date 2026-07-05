"use client";

import { useGetIdentity } from "@refinedev/core";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { homePathForRole } from "@/lib/roles";

/**
 * Role-based landing (E8-T01, V1.1 §6.1): the employer lands in the (work)
 * workbench, the employee in the (helper) PWA; agency has no Web identity and
 * is refused. The admin console (7 pages) remains reachable at its own URLs.
 */
export default function RootPage() {
  const router = useRouter();
  const { data: identity, isLoading } = useGetIdentity<{ role?: string }>();

  const role = identity?.role;
  const home = role ? homePathForRole(role) : null;

  useEffect(() => {
    if (!isLoading && home) router.replace(home);
  }, [isLoading, home, router]);

  if (isLoading) return <main style={{ padding: 24 }}>…</main>;
  if (role && home === null) {
    return <main style={{ padding: 24 }}>本账号无 Web 访问权限（中介无 Web 身份）。</main>;
  }
  return <main style={{ padding: 24 }}>正在进入…</main>;
}
