"use client";

import { useList } from "@refinedev/core";
import { useTranslations } from "next-intl";
import { ConsoleShell, shellStyles } from "@/app/components/console-shell";
import { StatusPill } from "@/app/components/ui/status-pill";
import { statusTone } from "@/app/components/ui/status-map";
import { tableStyles } from "@/app/components/ui/data-table";
import { LoadingState, ErrorState, EmptyState } from "@/app/components/ui/state-view";

interface ConsensusRow {
  entry_id: string;
  helper_member_id: string;
  state: string;
  confirmed_at: string | null;
  method: string | null;
  evidence_event_id: string | null;
}

interface EntryRow {
  id: string;
  canonical_text: string;
}

interface MemberRow {
  id: string;
  role: string;
  wa_id: string;
}

export default function ConsensusPage() {
  const t = useTranslations("admin.consensus");
  const ts = useTranslations("admin.status");
  const tc = useTranslations("admin.common");
  const { data, isLoading, isError } = useList<ConsensusRow>({ resource: "consensus" });
  const { data: entriesData } = useList<EntryRow>({ resource: "fkb-entries" });
  const { data: membersData } = useList<MemberRow>({ resource: "members" });

  const rows = data?.data ?? [];
  const entryIds = Array.from(new Set(rows.map((r) => r.entry_id)));
  const helperIds = Array.from(new Set(rows.map((r) => r.helper_member_id)));

  const cell = (entryId: string, helperId: string) =>
    rows.find((r) => r.entry_id === entryId && r.helper_member_id === helperId);

  const entryLabel = (entryId: string) => {
    const entry = entriesData?.data.find((e) => e.id === entryId);
    if (!entry) return entryId;
    return entry.canonical_text.length > 20
      ? `${entry.canonical_text.slice(0, 20)}…`
      : entry.canonical_text;
  };

  const helperLabel = (helperId: string) => {
    const member = membersData?.data.find((m) => m.id === helperId);
    return member ? member.wa_id : helperId;
  };

  return (
    <ConsoleShell>
      <h1 className={shellStyles.title}>{t("title")}</h1>

      {isLoading && <LoadingState label={tc("loading")} />}
      {isError && <ErrorState label={tc("error")} />}
      {!isLoading && !isError && rows.length === 0 && <EmptyState label={t("empty")} />}
      {!isLoading && !isError && rows.length > 0 && (
        <table className={tableStyles.table}>
          <thead>
            <tr>
              <th>{t("corner")}</th>
              {helperIds.map((helperId) => (
                <th key={helperId} className={tableStyles.mono}>{helperLabel(helperId)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {entryIds.map((entryId) => (
              <tr key={entryId}>
                <th className={tableStyles.text}>{entryLabel(entryId)}</th>
                {helperIds.map((helperId) => {
                  const c = cell(entryId, helperId);
                  return (
                    <td key={helperId} className={tableStyles.center}>
                      {c ? (
                        <StatusPill tone={statusTone(c.state)}>
                          {ts(c.state as "informed")}
                        </StatusPill>
                      ) : (
                        <span className={tableStyles.emptyCell}>—</span>
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </ConsoleShell>
  );
}
