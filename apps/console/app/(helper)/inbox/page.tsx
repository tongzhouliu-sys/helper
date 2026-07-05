"use client";

import { useTranslations } from "next-intl";

/** Employee inbox home (E8-T01 shell); timeline + TTS land in E8-T05. */
export default function HelperInboxPage() {
  const t = useTranslations("helper");
  return (
    <section>
      <h1>{t("inbox")}</h1>
    </section>
  );
}
