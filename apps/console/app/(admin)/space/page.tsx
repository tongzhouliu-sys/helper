"use client";

import { useTranslations } from "next-intl";
import { ConsoleShell, shellStyles } from "@/app/components/console-shell";
import { EmptyState } from "@/app/components/ui/state-view";

/** Nav skeleton for now — full space-config editing (GET/PATCH /space)
 * lands with a later console task. */
export default function SpacePage() {
  const t = useTranslations("admin.space");
  return (
    <ConsoleShell>
      <h1 className={shellStyles.title}>{t("title")}</h1>
      <EmptyState label={t("empty")} />
    </ConsoleShell>
  );
}
