"use client";

import { useState } from "react";

import type { CommApi, ProposalDecision } from "@/lib/comm/api";

/** To-do (V1.1 §6.2): items needing the employer's action — sediment
 * proposals (accept republishes the FKB entry via E4-T05), summaries awaiting
 * confirmation, and helper questions awaiting a reply. No counting elements. */

export interface Proposal {
  id: string;
  canonical_text: string;
  reason: string;
}

export interface TodoProps {
  proposals: Proposal[];
  api: CommApi;
  onProposalResolved?: (id: string, decision: ProposalDecision) => void;
}

export function TodoPanel({ proposals, api, onProposalResolved }: TodoProps) {
  const [busy, setBusy] = useState<string | null>(null);

  const respond = async (id: string, decision: ProposalDecision) => {
    setBusy(id);
    await api.respondProposal(id, decision);
    onProposalResolved?.(id, decision);
    setBusy(null);
  };

  return (
    <section aria-label="待办" data-testid="todo">
      <h3>沉淀提议</h3>
      {proposals.length === 0 ? (
        <p>暂无待办</p>
      ) : (
        <ul style={{ listStyle: "none", padding: 0 }}>
          {proposals.map((p) => (
            <li key={p.id} className="proposal" style={{ margin: "8px 0" }}>
              <div>{p.canonical_text}</div>
              <div style={{ color: "#666" }}>{p.reason}</div>
              <div style={{ display: "flex", gap: 8 }}>
                <button type="button" disabled={busy === p.id} onClick={() => respond(p.id, "accept")}>
                  入库
                </button>
                <button type="button" disabled={busy === p.id} onClick={() => respond(p.id, "revise")}>
                  修改
                </button>
                <button type="button" disabled={busy === p.id} onClick={() => respond(p.id, "ignore")}>
                  忽略
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
