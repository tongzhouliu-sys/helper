"use client";

import { useEffect, useState } from "react";
import { useTranslations } from "next-intl";

import { commApi, type ConsensusItem } from "@/lib/comm/api";
import { StandardsList } from "./standards-list";

/** My family standards page (E8-T07). */
export default function HelperStandardsPage() {
  const t = useTranslations("helper.standardsSection");
  const [items, setItems] = useState<ConsensusItem[]>([]);
  useEffect(() => {
    commApi.getMyConsensus().then(setItems).catch(() => undefined);
  }, []);
  return (
    <section>
      <h1>{t("title")}</h1>
      <StandardsList items={items} />
    </section>
  );
}
