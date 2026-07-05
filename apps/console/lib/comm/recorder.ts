/** Voice recorder abstraction (E8-T02): MediaRecorder in the browser, a stub
 * in tests. stop() resolves with the recorded audio blob (webm/opus). */
export interface Recorder {
  start(): Promise<void>;
  stop(): Promise<Blob>;
}

export class MediaRecorderRecorder implements Recorder {
  private recorder: MediaRecorder | null = null;
  private chunks: Blob[] = [];

  async start(): Promise<void> {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    this.chunks = [];
    this.recorder = new MediaRecorder(stream, { mimeType: "audio/webm" });
    this.recorder.ondataavailable = (e) => this.chunks.push(e.data);
    this.recorder.start();
  }

  stop(): Promise<Blob> {
    return new Promise((resolve) => {
      const recorder = this.recorder;
      if (!recorder) return resolve(new Blob([], { type: "audio/webm" }));
      recorder.onstop = () => {
        recorder.stream.getTracks().forEach((t) => t.stop());
        resolve(new Blob(this.chunks, { type: "audio/webm" }));
      };
      recorder.stop();
    });
  }
}
