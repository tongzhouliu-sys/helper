"use client";

import { useTranslations } from "next-intl";

import { InboxList } from "./inbox-list";

/** Employee inbox home (V1.1 §6.3). Live inbox data is loaded by the /me +
 * threads APIs (E8-T06/T07 wiring); this page renders the list shell. */
export default function HelperInboxPage() {
  const t = useTranslations("helper");
  return (
    <section>
      <h1>{t("inbox")}</h1>
      <InboxList items={[]} />
    </section>
  );
}
