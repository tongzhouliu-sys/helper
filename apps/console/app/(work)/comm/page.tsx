"use client";

import { useTranslations } from "next-intl";

/** Workbench home (E8-T01 shell): compose / timeline / to-do / summaries
 * blocks land in E8-T02–T04. */
export default function CommWorkbenchPage() {
  const t = useTranslations("workbench");
  return (
    <section>
      <h1>{t("title")}</h1>
      <ul>
        <li>{t("compose")}</li>
        <li>{t("timeline")}</li>
        <li>{t("todo")}</li>
        <li>{t("summaries")}</li>
      </ul>
    </section>
  );
}
