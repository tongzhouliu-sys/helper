import { redirect } from "next/navigation";

/** The console has no dashboard page (§7.3 P6 boundary) — the root
 * just lands on the first fully-built page; ConsoleShell's
 * <Authenticated> guard bounces to /login if there's no session yet. */
export default function RootPage() {
  redirect("/audit");
}
