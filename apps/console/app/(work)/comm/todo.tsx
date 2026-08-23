"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";

import { Button } from "@/app/components/ui/button";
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
  const t = useTranslations("workbench.todoPanel");
  const [busy, setBusy] = useState<string | null>(null);

  const respond = async (id: string, decision: ProposalDecision) => {
    setBusy(id);
    await api.respondProposal(id, decision);
    onProposalResolved?.(id, decision);
    setBusy(null);
  };

  const nonePending = proposals.length === 0 && summaries.length === 0 && questions.length === 0;

  return (
    <section aria-label={t("ariaSection")} data-testid="todo">
      {nonePending ? (
        <p data-testid="todo-empty">{t("empty")}</p>
      ) : (
        <>
          {proposals.length > 0 && (
            <>
              <h3>{t("sediment")}</h3>
              <ul style={list}>
                {proposals.map((p) => (
                  <li key={p.id} className="proposal" data-testid="todo-proposal" style={item}>
                    <div>{p.canonical_text}</div>
                    <div style={muted}>{p.reason}</div>
                    <div style={actions}>
                      <Button
                        variant="primary"
                        type="button"
                        disabled={busy === p.id}
                        onClick={() => respond(p.id, "accept")}
                      >
                        {t("accept")}
                      </Button>
                      <Button
                        variant="secondary"
                        type="button"
                        disabled={busy === p.id}
                        onClick={() => respond(p.id, "revise")}
                      >
                        {t("revise")}
                      </Button>
                      <Button
                        variant="secondary"
                        type="button"
                        disabled={busy === p.id}
                        onClick={() => respond(p.id, "ignore")}
                      >
                        {t("ignore")}
                      </Button>
                    </div>
                  </li>
                ))}
              </ul>
            </>
          )}

          {summaries.length > 0 && (
            <>
              <h3>{t("summaryConfirm")}</h3>
              <ul style={list}>
                {summaries.map((s) => (
                  <li key={s.id} data-testid="todo-summary" style={item}>
                    <div>
                      {t("periodSummary", {
                        period: s.period_type,
                        start: s.range_start,
                        end: s.range_end,
                      })}
                    </div>
                  </li>
                ))}
              </ul>
            </>
          )}

          {questions.length > 0 && (
            <>
              <h3>{t("questions")}</h3>
              <ul style={list}>
                {questions.map((q) => (
                  <li key={q.id} data-testid="todo-question" style={item}>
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

const list: React.CSSProperties = { listStyle: "none", padding: 0 };
const item: React.CSSProperties = { margin: "8px 0" };
const muted: React.CSSProperties = { color: "var(--muted-foreground)" };
const actions: React.CSSProperties = { display: "flex", gap: 8 };
