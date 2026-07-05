/**
 * Role-based landing (V1.1 §6.1, E8-T01). After login a member is routed by
 * `member.role` into the employer workbench (work) or the employee PWA
 * (helper). Agency has no Web identity (非目标) and is refused entry.
 */

export type MemberRole = "owner" | "helper" | "agency_contact";

const HOME_BY_ROLE: Record<string, string> = {
  owner: "/comm", // (work) — employer workbench
  helper: "/inbox", // (helper) — employee PWA
};

/** The landing path for a role, or null when the role has no Web identity. */
export function homePathForRole(role: string): string | null {
  return HOME_BY_ROLE[role] ?? null;
}

export function isWebEligible(role: string): boolean {
  return homePathForRole(role) !== null;
}
