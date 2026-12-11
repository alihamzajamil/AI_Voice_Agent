import type { ModelHealth, VoiceOptions, VoiceReply } from "../types/voice";

export async function fetchModelHealth(signal: AbortSignal): Promise<ModelHealth | null> {
  const response = await fetch("/api/health", { cache: "no-store", signal });
  if (response.status !== 200 && response.status !== 503) return null;
  const result: ModelHealth = await response.json();
  return result.models ? result : null;
}

export async function requestVoiceReply(
  wav: Blob,
  options: VoiceOptions,
  signal: AbortSignal,
): Promise<VoiceReply> {
  const query = new URLSearchParams({ voice: options.voice, speed: String(options.speed) });
  if (options.conversation_id) query.set("conversation_id", options.conversation_id);
  let response: Response;
  try {
    response = await fetch(`/api/voice?${query}`, {
      method: "POST",
      headers: { "Content-Type": "audio/wav" },
      body: wav,
      signal,
    });
  } catch (error) {
    if (signal.aborted) throw error;
    throw new Error("Could not reach the local API. Check that FastAPI is running.");
  }

  const result = await response.json().catch(() => null);
  if (response.ok && result?.turn_id && result?.audio?.data_base64) {
    const { data_base64, ...audio } = result.audio;
    const bytes = Uint8Array.from(atob(data_base64), (character) => character.charCodeAt(0));
    return { ...result, audio: { ...audio, wav: new Blob([bytes], { type: audio.content_type }) } };
  }
  if (typeof result?.detail?.message === "string") throw new Error(result.detail.message);
  if (response.status >= 500) {
    throw new Error("The local API is unavailable. Check the FastAPI and llama-server terminals.");
  }
  throw new Error("The local API could not process this recording.");
}
