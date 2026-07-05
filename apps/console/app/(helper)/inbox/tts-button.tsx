"use client";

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
  return (
    <button type="button" aria-label="播放" onClick={() => speaker.speak(text, lang)}>
      ▶ 播放
    </button>
  );
}
