"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useTranslations } from "next-intl";
import { ApiError, apiFetch } from "@/lib/api-client";
import { ConsoleShell, shellStyles } from "@/app/components/console-shell";
import { Button } from "@/app/components/ui/button";
import { tableStyles } from "@/app/components/ui/data-table";
import { Select, Textarea } from "@/app/components/ui/form-controls";

type Step = "upload" | "processing" | "review" | "done";

interface DraftEntry {
  layer: string;
  level: string;
  canonical_text: string;
  reason: string;
}

interface ImportJobResponse {
  job_id: string;
  status: string;
  filename: string;
  entries: DraftEntry[];
  error?: string | null;
}

interface ReviewRow extends DraftEntry {
  included: boolean;
}

const LAYER_OPTIONS = ["l1_fact", "l2_standard"];
const LEVEL_OPTIONS = ["safety_redline", "hard_standard", "preference"];

export default function FkbImportPage() {
  const t = useTranslations("admin.import");
  const tl = useTranslations("admin.level");
  const tlay = useTranslations("admin.layer");
  const [step, setStep] = useState<Step>("upload");
  const [file, setFile] = useState<File | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [rows, setRows] = useState<ReviewRow[]>([]);
  const [publishedCount, setPublishedCount] = useState(0);
  const [error, setError] = useState<string | null>(null);

  async function handleUpload(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    try {
      const job = await apiFetch<ImportJobResponse>("/fkb/import", {
        method: "POST",
        body: form,
      });
      setJobId(job.job_id);
      setStep("processing");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "上传失败，请重试。");
    }
  }

  useEffect(() => {
    if (step !== "processing" || !jobId) return;
    let active = true;
    const timer = setInterval(async () => {
      try {
        const job = await apiFetch<ImportJobResponse>(`/fkb/import/${jobId}`);
        if (!active) return;
        if (job.status === "completed") {
          setRows(job.entries.map((entry) => ({ ...entry, included: true })));
          setStep("review");
        } else if (job.status === "failed") {
          setError(job.error ?? "解析失败，请检查文档后重试。");
          setStep("upload");
        }
      } catch (err) {
        if (!active) return;
        setError(err instanceof ApiError ? err.message : "查询解析状态失败。");
        setStep("upload");
      }
    }, 2000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [step, jobId]);

  function updateRow(index: number, patch: Partial<ReviewRow>) {
    setRows((prev) => prev.map((row, i) => (i === index ? { ...row, ...patch } : row)));
  }

  async function handlePublish() {
    if (!jobId) return;
    setError(null);
    const approved = rows
      .filter((row) => row.included)
      .map(({ layer, level, canonical_text, reason }) => ({ layer, level, canonical_text, reason }));
    try {
      const res = await apiFetch<{ published_entry_ids: string[] }>(
        `/fkb/import/${jobId}/review`,
        { method: "POST", body: JSON.stringify({ approved_entries: approved }) },
      );
      setPublishedCount(res.published_entry_ids.length);
      setStep("done");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "发布失败，请重试。");
    }
  }

  function reset() {
    setStep("upload");
    setFile(null);
    setJobId(null);
    setRows([]);
    setPublishedCount(0);
    setError(null);
  }

  const includedCount = rows.filter((row) => row.included).length;

  return (
    <ConsoleShell>
      <h1 className={shellStyles.title}>{t("title")}</h1>
      <p>
        <Link href="/fkb-entries">{t("back")}</Link>
      </p>

      {step === "upload" && (
        <form onSubmit={handleUpload}>
          <p>{t("hint")}</p>
          <input
            type="file"
            accept=".md,.docx,.pdf"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            required
          />
          <Button type="submit" variant="primary" disabled={!file}>
            {t("upload")}
          </Button>
        </form>
      )}

      {step === "processing" && <p>{t("processing")}</p>}

      {step === "review" && (
        <>
          <p>{t("reviewIntro", { count: rows.length })}</p>
          <table className={tableStyles.table}>
            <thead>
              <tr>
                <th>{t("include")}</th>
                <th>{t("layer")}</th>
                <th>{t("level")}</th>
                <th>{t("content")}</th>
                <th>{t("reason")}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row, index) => (
                <tr key={index}>
                  <td>
                    <input
                      type="checkbox"
                      checked={row.included}
                      onChange={(e) => updateRow(index, { included: e.target.checked })}
                    />
                  </td>
                  <td>
                    <Select
                      value={row.layer}
                      onChange={(e) => updateRow(index, { layer: e.target.value })}
                    >
                      {LAYER_OPTIONS.map((l) => (
                        <option key={l} value={l}>{tlay(l as "l1_fact")}</option>
                      ))}
                    </Select>
                  </td>
                  <td>
                    <Select
                      value={row.level}
                      onChange={(e) => updateRow(index, { level: e.target.value })}
                    >
                      {LEVEL_OPTIONS.map((lv) => (
                        <option key={lv} value={lv}>{tl(lv as "safety_redline")}</option>
                      ))}
                    </Select>
                  </td>
                  <td>
                    <Textarea
                      value={row.canonical_text}
                      onChange={(e) => updateRow(index, { canonical_text: e.target.value })}
                    />
                  </td>
                  <td>
                    <Textarea
                      value={row.reason}
                      onChange={(e) => updateRow(index, { reason: e.target.value })}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <Button variant="primary" onClick={handlePublish} disabled={includedCount === 0}>
            {t("publish", { count: includedCount })}
          </Button>
        </>
      )}

      {step === "done" && (
        <>
          <p>{t("done", { count: publishedCount })}</p>
          <p>
            <Link href="/fkb-entries">{t("viewList")}</Link>
          </p>
          <Button variant="secondary" onClick={reset}>{t("next")}</Button>
        </>
      )}

      {error && <p style={{ color: "var(--danger)" }}>{error}</p>}
    </ConsoleShell>
  );
}
