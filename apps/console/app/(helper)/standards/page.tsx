"use client";

import { useEffect, useState } from "react";

import { commApi, type ConsensusItem } from "@/lib/comm/api";
import { StandardsList } from "./standards-list";

/** My family standards page (E8-T07). */
export default function HelperStandardsPage() {
  const [items, setItems] = useState<ConsensusItem[]>([]);
  useEffect(() => {
    commApi.getMyConsensus().then(setItems).catch(() => undefined);
  }, []);
  return (
    <section>
      <h1>我的家庭标准</h1>
      <StandardsList items={items} />
    </section>
  );
}
