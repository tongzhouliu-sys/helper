"use client";

import { useTranslations } from "next-intl";

import { Button } from "@/app/components/ui/button";
import { WebSpeechSpeaker, type Speaker } from "@/lib/helper/tts";

/** Per-message TTS control (V1.1 §6.3). Speaker is injectable for tests. */
export function TtsButton({
  text,
  lang,
  speaker = new WebSpeechSpeaker(),
}: {
  text: string;
  lang: string;
  speaker?: Speaker;
}) {
  const t = useTranslations("helper.inboxSection");
  return (
    <Button variant="ghost" type="button" aria-label={t("play")} onClick={() => speaker.speak(text, lang)}>
      ▶ {t("play")}
    </Button>
  );
}
