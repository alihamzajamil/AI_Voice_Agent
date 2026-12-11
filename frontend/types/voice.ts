export const VOICES = {
  af_heart: "Heart",
  am_michael: "Michael",
  bf_emma: "Emma",
} as const;

export type Voice = keyof typeof VOICES;

export interface VoiceOptions {
  voice: Voice;
  speed: number;
  conversation_id?: string;
}

export interface SavedTurn {
  turn_id: string;
  transcript: string;
  reply: string;
  tools?: string[];
  latency_ms: {
    transcription: number;
    generation: number;
    synthesis: number;
    total: number;
  };
}

export interface VoiceReply extends SavedTurn {
  audio: {
    wav: Blob;
    content_type: "audio/wav";
    engine: "kokoro" | "piper";
    voice: string;
  };
}

export type ConversationTurn = SavedTurn & { audio?: VoiceReply["audio"] };

export interface ModelHealth {
  status: "ready" | "unavailable";
  busy: boolean;
  vad?: "ready" | "missing" | "unavailable";
  resources?: { cpu_percent: number | null; ram_used_bytes: number; ram_total_bytes: number };
  models: {
    whisper: "available" | "missing";
    llama: "ready" | "loading" | "unavailable";
    kokoro: "available" | "loaded" | "missing";
    piper: "available" | "loaded" | "missing";
  };
}

export interface Conversation {
  id: string;
  title?: string | null;
  saved?: boolean;
  turns: ConversationTurn[];
}
