"use client";

import { useCallback, useEffect, useState } from "react";
import { useTranslations } from "next-intl";

import { ConsoleShell, shellStyles } from "@/app/components/console-shell";
import { Button } from "@/app/components/ui/button";
import { Input, Select } from "@/app/components/ui/form-controls";
import { ErrorState, LoadingState } from "@/app/components/ui/state-view";
import { apiFetch } from "@/lib/api-client";

interface SpaceConfig {
  id: string;
  canonical_language: string;
  language_set: string[];
  config: Record<string, unknown>;
}

const SUPPORTED_LANGUAGES = ["zh", "en", "tl", "id"] as const;

/** Space config (E10-T11): read GET /space, edit canonical language and
 * language set, save via PATCH /space with success/failure feedback. No
 * statistics element (G1). */
export default function SpacePage() {
  const t = useTranslations("admin.space");
  const tc = useTranslations("admin.common");
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [canonical, setCanonical] = useState<string>("");
  const [languageSet, setLanguageSet] = useState<string[]>([]);
  const [feedback, setFeedback] = useState<string | null>(null);

  const load = useCallback(() => {
    setStatus("loading");
    apiFetch<SpaceConfig>("/space")
      .then((config) => {
        setCanonical(config.canonical_language);
        setLanguageSet(config.language_set);
        setStatus("ready");
      })
      .catch(() => setStatus("error"));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const toggleLanguage = (lang: string) => {
    setLanguageSet((prev) =>
      prev.includes(lang) ? prev.filter((l) => l !== lang) : [...prev, lang],
    );
    setFeedback(null);
  };

  const save = async () => {
    setFeedback(null);
    try {
      await apiFetch("/space", {
        method: "PATCH",
        body: JSON.stringify({ canonical_language: canonical, language_set: languageSet }),
      });
      setFeedback("saved");
    } catch {
      setFeedback("saveFailed");
    }
  };

  return (
    <ConsoleShell>
      <h1 className={shellStyles.title}>{t("title")}</h1>
      {status === "loading" && <LoadingState label={tc("loading")} />}
      {status === "error" && <ErrorState label={t("loadFailed")} onRetry={load} />}
      {status === "ready" && (
        <form
          data-testid="space-form"
          style={{ display: "grid", gap: 20, maxWidth: 480 }}
          onSubmit={(e) => {
            e.preventDefault();
            save();
          }}
        >
          <label style={{ display: "grid", gap: 6 }}>
            <span>{t("canonicalLanguage")}</span>
            <Select
              value={canonical}
              onChange={(e) => {
                setCanonical(e.target.value);
                setFeedback(null);
              }}
              data-testid="canonical-language"
            >
              {SUPPORTED_LANGUAGES.map((lang) => (
                <option key={lang} value={lang}>
                  {lang}
                </option>
              ))}
            </Select>
            <small>{t("canonicalLanguageHint")}</small>
          </label>

          <fieldset style={{ display: "grid", gap: 8, border: 0, padding: 0, margin: 0 }}>
            <legend>{t("languageSet")}</legend>
            {SUPPORTED_LANGUAGES.map((lang) => (
              <label key={lang} style={{ display: "flex", gap: 8, alignItems: "center" }}>
                <Input
                  type="checkbox"
                  checked={languageSet.includes(lang)}
                  onChange={() => toggleLanguage(lang)}
                  data-testid={`lang-${lang}`}
                />
                {lang}
              </label>
            ))}
            <small>{t("languageSetHint")}</small>
          </fieldset>

          <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
            <Button variant="primary" type="submit" data-testid="save-space">
              {t("save")}
            </Button>
            {feedback === "saved" && (
              <span role="status" data-testid="save-feedback">
                {t("saved")}
              </span>
            )}
            {feedback === "saveFailed" && (
              <span role="alert" data-testid="save-feedback">
                {t("saveFailed")}
              </span>
            )}
          </div>
        </form>
      )}
    </ConsoleShell>
  );
}
