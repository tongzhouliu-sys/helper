"use client";

import { useLogout } from "@refinedev/core";
import { useEffect, useState } from "react";
import { useTranslations } from "next-intl";

import { Button } from "@/app/components/ui/button";
import { Select } from "@/app/components/ui/form-controls";
import { useLocale, LOCALES, type Locale } from "@/lib/i18n";
import { PushSettings } from "./push-settings";

/** Employee settings (V1.1 §6.3): interface language, voice-playback toggle,
 * and logout. Notification permission is E8-T08. No evaluation/stats element. */
const PLAYBACK_KEY = "tts_playback_enabled";

export default function HelperSettingsPage() {
  const t = useTranslations("helper.settingsSection");
  const { locale, setLocale } = useLocale();
  const { mutate: logout } = useLogout();
  const [playback, setPlayback] = useState(true);

  useEffect(() => {
    setPlayback(window.localStorage.getItem(PLAYBACK_KEY) !== "off");
  }, []);

  const togglePlayback = () => {
    const next = !playback;
    setPlayback(next);
    window.localStorage.setItem(PLAYBACK_KEY, next ? "on" : "off");
  };

  return (
    <section>
      <h1>{t("title")}</h1>
      <label style={field}>
        {t("interfaceLanguage")}
        <Select value={locale} onChange={(e) => setLocale(e.target.value as Locale)}>
          {LOCALES.map((l) => (
            <option key={l} value={l}>
              {l}
            </option>
          ))}
        </Select>
      </label>
      <div style={field}>
        <label>
          <input type="checkbox" checked={playback} onChange={togglePlayback} /> {t("voicePlayback")}
        </label>
      </div>
      <PushSettings />
      <Button variant="secondary" type="button" onClick={() => logout()}>
        {t("logout")}
      </Button>
    </section>
  );
}

const field: React.CSSProperties = {
  display: "grid",
  gap: 4,
  margin: "12px 0",
  color: "var(--foreground)",
};
