"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError, apiFetch } from "@/lib/api-client";
import { ConsoleShell } from "../../components/console-shell";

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

// The importer only ever proposes l1_fact / l2_standard (l3–l5 are
// system-populated); restrict the reviewer's layer dropdown to match.
const LAYER_OPTIONS = ["l1_fact", "l2_standard"];
const LEVEL_OPTIONS = ["safety_redline", "hard_standard", "preference"];

/**
 * Cold-start import wizard (§5.8, §7.2, E4-T07): upload a document →
 * poll the worker parse job → review/edit each draft entry → batch
 * publish the approved subset. Upload and the poll/review calls bypass
 * the Refine data provider (multipart upload and a non-BaseRecord job
 * shape don't fit its verbs) and hit apiFetch directly, same as the
 * login page's OTP step.
 */
export default function FkbImportPage() {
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

  // Poll the parse job (no fractional progress — just a status string).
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
      <h1>从文档导入 FKB 条目</h1>
      <p>
        <Link href="/fkb-entries">← 返回条目列表</Link>
      </p>

      {step === "upload" && (
        <form onSubmit={handleUpload}>
          <p>支持 Markdown（.md）、Word（.docx）、PDF。</p>
          <input
            type="file"
            accept=".md,.docx,.pdf"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            required
          />
          <button type="submit" disabled={!file}>
            上传并解析
          </button>
        </form>
      )}

      {step === "processing" && <p>解析中…（文档正在结构化为条目草案）</p>}

      {step === "review" && (
        <>
          <p>共解析出 {rows.length} 条草案，勾选并按需编辑后批量发布。</p>
          <table style={{ width: "100%", borderCollapse: "collapse" }}>
            <thead>
              <tr>
                <th style={cellStyle}>纳入</th>
                <th style={cellStyle}>层级</th>
                <th style={cellStyle}>强度</th>
                <th style={cellStyle}>内容</th>
                <th style={cellStyle}>原因</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row, index) => (
                <tr key={index}>
                  <td style={cellStyle}>
                    <input
                      type="checkbox"
                      checked={row.included}
                      onChange={(e) => updateRow(index, { included: e.target.checked })}
                    />
                  </td>
                  <td style={cellStyle}>
                    <select
                      value={row.layer}
                      onChange={(e) => updateRow(index, { layer: e.target.value })}
                    >
                      {LAYER_OPTIONS.map((l) => (
                        <option key={l} value={l}>{l}</option>
                      ))}
                    </select>
                  </td>
                  <td style={cellStyle}>
                    <select
                      value={row.level}
                      onChange={(e) => updateRow(index, { level: e.target.value })}
                    >
                      {LEVEL_OPTIONS.map((lv) => (
                        <option key={lv} value={lv}>{lv}</option>
                      ))}
                    </select>
                  </td>
                  <td style={cellStyle}>
                    <textarea
                      value={row.canonical_text}
                      onChange={(e) => updateRow(index, { canonical_text: e.target.value })}
                    />
                  </td>
                  <td style={cellStyle}>
                    <textarea
                      value={row.reason}
                      onChange={(e) => updateRow(index, { reason: e.target.value })}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <button onClick={handlePublish} disabled={includedCount === 0}>
            批量发布（{includedCount} 条）
          </button>
        </>
      )}

      {step === "done" && (
        <>
          <p>已发布 {publishedCount} 条条目。</p>
          <p>
            <Link href="/fkb-entries">查看条目列表</Link>
          </p>
          <button onClick={reset}>继续导入下一份文档</button>
        </>
      )}

      {error && <p style={{ color: "red" }}>{error}</p>}
    </ConsoleShell>
  );
}

const cellStyle: React.CSSProperties = {
  border: "1px solid #ddd",
  padding: "0.5rem",
  textAlign: "left",
  verticalAlign: "top",
};