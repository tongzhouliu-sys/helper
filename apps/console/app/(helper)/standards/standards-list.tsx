"use client";

import Link from "next/link";

import type { ConsensusItem } from "@/lib/comm/api";

/** My family standards (V1.1 §6.3, G2 transparency): the frozen own-language
 * text, the reason, and the helper's own consensus state per entry — data
 * rendered exactly from /me/consensus. "有疑问" jumps straight to clarification
 * compose. No evaluation/score element. */

const STATE_LABEL: Record<string, string> = {
  uninformed: "未告知",
  informed: "已告知",
  understood: "已理解",
  deviation: "有偏差",
  revising: "修订中",
};

export function StandardsList({ items }: { items: ConsensusItem[] }) {
  if (items.length === 0) return <p>暂无家庭标准</p>;
  return (
    <ul data-testid="standards" style={{ listStyle: "none", padding: 0 }}>
      {items.map((item) => (
        <li key={item.entry_id} className="standard-item" style={{ padding: "12px 0" }}>
          <p className="standard-text" data-testid="standard-text">
            {item.canonical_text}
          </p>
          <p className="standard-reason" style={{ color: "#666" }}>
            原因：{item.reason}
          </p>
          <p className="standard-state" data-testid="standard-state">
            我的状态：{STATE_LABEL[item.state] ?? item.state}
          </p>
          <Link href="/record">有疑问</Link>
        </li>
      ))}
    </ul>
  );
}
