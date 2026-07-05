/** Text-to-speech abstraction (E8-T05): the Web Speech API in the browser, a
 * stub in tests. The employee inbox reads a message aloud in their language. */
export interface Speaker {
  speak(text: string, lang: string): void;
}

export class WebSpeechSpeaker implements Speaker {
  speak(text: string, lang: string): void {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = lang;
    window.speechSynthesis.speak(utterance);
  }
}
