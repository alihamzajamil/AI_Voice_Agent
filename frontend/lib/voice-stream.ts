import type { VoiceOptions, VoiceReply } from "../types/voice";
import type { Microphone } from "./microphone";

type Reply = Omit<VoiceReply, "audio"> & { audio: Omit<VoiceReply["audio"], "wav"> };
type Message =
  | { type: "ready" | "processing" | "speech_started" }
  | { type: "transcript"; text: string; final: boolean }
  | { type: "reply" } & Reply
  | { type: "error"; code: string; message: string };

export class VoiceStreamError extends Error {
  constructor(readonly code: string, message: string) { super(message); }
}

interface StreamEvents {
  ready: (end: () => void) => void;
  processing: () => void;
  speechStarted: () => void;
  transcript: (text: string, final: boolean) => void;
}

export function streamVoiceTurn(
  microphone: Microphone,
  options: VoiceOptions & { mode: "manual" | "hands_free" },
  signal: AbortSignal,
  events: StreamEvents,
): Promise<VoiceReply> {
  signal.throwIfAborted();
  const url = new URL("/api/voice/stream", window.location.href);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  const socket = new WebSocket(url);
  socket.binaryType = "arraybuffer";

  return new Promise((resolve, reject) => {
    let reply: Reply | undefined;
    let finished = false;
    let processing = false;
    let timeout = setTimeout(() => fail(new Error("The local voice stream did not connect.")), 8000);

    function cleanup() {
      finished = true;
      clearTimeout(timeout);
      signal.removeEventListener("abort", abort);
      microphone.pause();
      socket.close();
    }

    function fail(error: unknown) {
      if (finished) return;
      cleanup();
      reject(error);
    }

    function abort() { fail(signal.reason); }
    signal.addEventListener("abort", abort, { once: true });

    socket.onopen = () => socket.send(JSON.stringify({ type: "start", ...options }));
    socket.onclose = () => fail(new Error("The local voice stream disconnected. Try again when FastAPI is running."));
    socket.onerror = () => fail(new Error("Could not connect to the local voice stream. Check FastAPI."));
    socket.onmessage = ({ data }: MessageEvent<string | ArrayBuffer>) => {
      if (finished) return;
      if (data instanceof ArrayBuffer) {
        if (!reply || !data.byteLength) {
          fail(new Error("The voice stream returned invalid reply audio."));
          return;
        }
        const audio = { ...reply.audio, wav: new Blob([data], { type: reply.audio.content_type }) };
        cleanup();
        resolve({ ...reply, audio });
        return;
      }

      try {
        const message: Message = JSON.parse(data);
        switch (message.type) {
          case "ready":
            clearTimeout(timeout);
            microphone.resume((packet) => {
              if (socket.readyState !== WebSocket.OPEN) return;
              if (socket.bufferedAmount > 256_000) fail(new Error("The voice stream could not keep up with the microphone."));
              else socket.send(packet);
            });
            events.ready(() => {
              void microphone.finish().then(() => {
                if (!finished && !processing) socket.send(JSON.stringify({ type: "end" }));
              }).catch((error) => { if (!processing) fail(error); });
            });
            break;
          case "processing":
            processing = true;
            microphone.pause();
            timeout = setTimeout(() => fail(new Error("The local models took too long to reply.")), 180_000);
            events.processing();
            break;
          case "transcript": events.transcript(message.text, message.final); break;
          case "speech_started": events.speechStarted(); break;
          case "reply": reply = message; break;
          case "error": fail(new VoiceStreamError(message.code, message.message)); break;
          default: fail(new Error("The local voice stream returned an invalid message."));
        }
      } catch (error) {
        fail(error);
      }
    };
  });
}
