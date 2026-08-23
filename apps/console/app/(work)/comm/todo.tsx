"use client";

import { useState } from "react";

import type { CommApi, ProposalDecision, SummaryView } from "@/lib/comm/api";

/** To-do (V1.1 §6.2): items needing the employer's action — sediment
 * proposals (accept republishes the FKB entry via E4-T05), summaries awaiting
 * confirmation, and helper questions awaiting a reply. No counting elements. */

export interface Proposal {
  id: string;
  canonical_text: string;
  reason: string;
}

export interface QuestionTodo {
  id: string;
  preview: string;
}

export interface TodoProps {
  proposals: Proposal[];
  summaries: SummaryView[];
  questions: QuestionTodo[];
  api: CommApi;
  onProposalResolved?: (id: string, decision: ProposalDecision) => void;
}

export function TodoPanel({
  proposals,
  summaries,
  questions,
  api,
  onProposalResolved,
}: TodoProps) {
  const [busy, setBusy] = useState<string | null>(null);

  const respond = async (id: string, decision: ProposalDecision) => {
    setBusy(id);
    await api.respondProposal(id, decision);
    onProposalResolved?.(id, decision);
    setBusy(null);
  };

  const nonePending = proposals.length === 0 && summaries.length === 0 && questions.length === 0;

  return (
    <section aria-label="待办" data-testid="todo">
      {nonePending ? (
        <p data-testid="todo-empty">暂无待办</p>
      ) : (
        <>
          {proposals.length > 0 && (
            <>
              <h3>沉淀提议</h3>
              <ul style={{ listStyle: "none", padding: 0 }}>
                {proposals.map((p) => (
                  <li key={p.id} className="proposal" data-testid="todo-proposal" style={{ margin: "8px 0" }}>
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
            </>
          )}

          {summaries.length > 0 && (
            <>
              <h3>总结待确认</h3>
              <ul style={{ listStyle: "none", padding: 0 }}>
                {summaries.map((s) => (
                  <li key={s.id} data-testid="todo-summary" style={{ margin: "8px 0" }}>
                    <div>
                      周期总结 · {s.period_type} · {s.range_start} ~ {s.range_end}
                    </div>
                  </li>
                ))}
              </ul>
            </>
          )}

          {questions.length > 0 && (
            <>
              <h3>雇员提问待回应</h3>
              <ul style={{ listStyle: "none", padding: 0 }}>
                {questions.map((q) => (
                  <li key={q.id} data-testid="todo-question" style={{ margin: "8px 0" }}>
                    <div>{q.preview}</div>
                  </li>
                ))}
              </ul>
            </>
          )}
        </>
      )}
    </section>
  );
}
