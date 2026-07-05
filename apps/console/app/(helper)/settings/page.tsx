"use client";

import { useLogout } from "@refinedev/core";
import { useEffect, useState } from "react";

import { useLocale, LOCALES, type Locale } from "@/lib/i18n";
import { PushSettings } from "./push-settings";

/** Employee settings (V1.1 §6.3): interface language, voice-playback toggle,
 * and logout. Notification permission is E8-T08. No evaluation/stats element. */
const PLAYBACK_KEY = "tts_playback_enabled";

export default function HelperSettingsPage() {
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
      <h1>设置</h1>
      <label>
        界面语言
        <select value={locale} onChange={(e) => setLocale(e.target.value as Locale)}>
          {LOCALES.map((l) => (
            <option key={l} value={l}>
              {l}
            </option>
          ))}
        </select>
      </label>
      <div>
        <label>
          <input type="checkbox" checked={playback} onChange={togglePlayback} /> 语音播报
        </label>
      </div>
      <PushSettings />
      <button type="button" onClick={() => logout()}>
        登出
      </button>
    </section>
  );
}
