"use client";

import { AudioLines, ChevronDown, Moon, PanelLeft, Sun, Trash2, Upload, X } from "lucide-react";
import { useEffect, useEffectEvent, useRef, useState } from "react";

import { useModelHealth } from "../hooks/use-model-health";
import { useConversations } from "../hooks/use-conversations";
import { openMicrophone } from "../lib/microphone";
import { requestTextReply, requestVoiceReply } from "../lib/voice-api";
import { streamVoiceTurn, VoiceStreamError } from "../lib/voice-stream";
import { checkWavFile } from "../lib/wav";
import { VOICES, type ConversationTurn, type ModelHealth, type Voice, type VoiceReply } from "../types/voice";
import { conversationTitle, Sidebar } from "./sidebar";
import { TextComposer } from "./text-composer";
import { Transcript } from "./transcript";
import { VoiceStage, type Activity } from "./voice-stage";

const THEME_KEY = "local-voice-theme";
const SPEEDS = [0.5, 0.75, 1, 1.25, 1.5, 2];
const GIB = 1024 ** 3;
const PLAYBACK_NEEDS_CLICK = "Your browser blocked automatic playback. Click Play under the assistant’s reply.";
const PLAYBACK_FAILED = "The reply could not play. Click Play to try again.";

type InputSource = "button" | "space" | "file" | "hands_free" | "text";
interface PendingTurn {
  controller: AbortController;
  conversationId: string;
  source: InputSource;
  send?: (() => void) | null;
}

function ThemeToggle() {
  useEffect(() => {
    try {
      const saved = localStorage.getItem(THEME_KEY);
      if (saved === "light") document.documentElement.dataset.theme = saved;
    } catch {
      // Browser storage is optional for changing the theme.
    }
  }, []);

  function toggle() {
    const root = document.documentElement;
    const theme = root.dataset.theme === "light" ? "dark" : "light";
    root.dataset.theme = theme;
    try {
      localStorage.setItem(THEME_KEY, theme);
    } catch {
      // The current theme still applies when browser storage is disabled.
    }
  }

  return (
    <button type="button" className="icon-button theme-button" aria-label="Toggle color theme" onClick={toggle}>
      <Sun size={18} className="dark-theme-icon" aria-hidden="true" />
      <Moon size={18} className="light-theme-icon" aria-hidden="true" />
    </button>
  );
}

function ModelStatus({ health }: { health: ModelHealth | null | undefined }) {
  let label = "Checking models";
  let tone = "waiting";
  if (health === null) {
    label = "API offline";
    tone = "offline";
  } else if (health?.status === "ready") {
    label = health.busy ? "Models busy" : "Models ready";
    tone = health.busy ? "waiting" : "ready";
  } else if (health && health.models.llama !== "loading") {
    label = "Models unavailable";
    tone = "offline";
  } else if (health) {
    label = "Loading models";
  }

  return (
    <details className="model-status">
      <summary data-tone={tone}>
        <span className="status-dot" aria-hidden="true" />
        <span role="status">{label}</span>
        <ChevronDown size={14} aria-hidden="true" />
      </summary>
      <div className="model-status-panel">
        {health ? (
          <dl>
            <div><dt>Whisper.cpp</dt><dd>{health.models.whisper}</dd></div>
            <div><dt>llama-server</dt><dd>{health.models.llama}</dd></div>
            <div><dt>Kokoro</dt><dd>{health.models.kokoro}</dd></div>
            <div><dt>Piper</dt><dd>{health.models.piper}</dd></div>
            <div><dt>Silero VAD</dt><dd>{health.vad ?? "missing"}</dd></div>
            {health.resources && (
              <>
                <div><dt>Mac CPU</dt><dd>{health.resources.cpu_percent === null ? "Sampling" : `${Math.round(health.resources.cpu_percent)}%`}</dd></div>
                <div><dt>Mac RAM</dt><dd>{(health.resources.ram_used_bytes / GIB).toFixed(1)} / {(health.resources.ram_total_bytes / GIB).toFixed(0)} GiB</dd></div>
              </>
            )}
          </dl>
        ) : (
          <p>{health === null ? "Start FastAPI to connect the local engines." : "Waiting for the local API."}</p>
        )}
      </div>
    </details>
  );
}

function inputError(error: unknown) {
  if (error instanceof DOMException) {
    if (error.name === "NotAllowedError" || error.name === "SecurityError") {
      return "Microphone access was denied. Allow it in your browser or upload a WAV.";
    }
    if (error.name === "NotFoundError") return "No microphone was found. Connect one or upload a WAV.";
    if (error.name === "NotReadableError") return "The browser could not use the microphone. Check macOS microphone access and try again.";
  }
  return error instanceof Error ? error.message : "Something went wrong during the voice turn. Try again.";
}

export function VoiceConsole() {
  const { health, refresh } = useModelHealth();
  const [voice, setVoice] = useState<Voice>("af_heart");
  const [speed, setSpeed] = useState(1);
  const [activity, setActivity] = useState<Activity>("idle");
  const [analyser, setAnalyser] = useState<AnalyserNode | null>(null);
  const [playingId, setPlayingId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [handsFree, setHandsFree] = useState(false);
  const [draft, setDraft] = useState<{ conversationId: string; text: string; final: boolean }>();

  const history = useConversations(!!health, setError);
  const { items: conversations, selected: conversation, selectedId, selection } = history;
  const active = useRef<PendingTurn | null>(null);
  const player = useRef<HTMLAudioElement>(null);
  const playbackSource = useRef<{ id: string; url: string } | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const conversationDrawer = useRef<HTMLDialogElement>(null);

  const ready = health?.status === "ready";
  const canUseText = !!health && health.models.llama === "ready"
    && (health.models.kokoro !== "missing" || health.models.piper !== "missing")
    && !health.busy && history.historyReady && !deleting;
  const canStart = ready && canUseText;

  useEffect(() => {
    const audio = player.current;
    return () => {
      active.current?.controller.abort();
      active.current = null;
      audio?.pause();
      if (playbackSource.current) URL.revokeObjectURL(playbackSource.current.url);
      playbackSource.current = null;
    };
  }, []);

  function pauseReply() {
    player.current?.pause();
    setPlayingId(null);
  }

  async function playReply(turn: ConversationTurn, autoplay = false) {
    const audio = player.current;
    if (!audio || !turn.audio) return;
    try {
      if (playbackSource.current?.id !== turn.turn_id) {
        pauseReply();
        if (playbackSource.current) URL.revokeObjectURL(playbackSource.current.url);
        const url = URL.createObjectURL(turn.audio.wav);
        playbackSource.current = { id: turn.turn_id, url };
        audio.src = url;
      }
      await audio.play();
      setError((message) => message === PLAYBACK_NEEDS_CLICK || message === PLAYBACK_FAILED ? "" : message);
    } catch (cause) {
      if (playbackSource.current?.id !== turn.turn_id) return;
      if (cause instanceof DOMException) {
        if (cause.name === "AbortError") return;
        if (autoplay && cause.name === "NotAllowedError") {
          setError(PLAYBACK_NEEDS_CLICK);
          return;
        }
      }
      if (!active.current || autoplay || handsFree) setError(PLAYBACK_FAILED);
    }
  }

  function beginTurn(source: InputSource) {
    if (active.current || !(source === "text" ? canUseText : canStart)) return null;
    const job: PendingTurn = {
      controller: new AbortController(),
      conversationId: selectedId,
      source,
    };
    active.current = job;
    pauseReply();
    setError("");
    setActivity(source === "file" || source === "text" ? "processing" : "permission");
    return job;
  }

  function finishTurn(job: PendingTurn) {
    if (active.current !== job) return;
    active.current = null;
    job.controller.abort();
    setActivity("idle");
    setAnalyser(null);
    setDraft(undefined);
    setHandsFree(false);
    refresh();
  }

  function addReply(job: PendingTurn, turn: VoiceReply) {
    setDraft(undefined);
    history.append(job.conversationId, turn);
  }

  async function submitMessage(content: File | string) {
    const job = beginTurn(typeof content === "string" ? "text" : "file");
    if (!job) return false;
    const { signal } = job.controller;
    try {
      if (typeof content !== "string") await checkWavFile(content);
      job.conversationId = await history.ensure(conversation, signal);
      const options = { voice, speed, conversation_id: job.conversationId };
      if (typeof content === "string") setDraft({ conversationId: job.conversationId, text: content, final: true });
      const turn = typeof content === "string"
        ? await requestTextReply(content, options, signal)
        : await requestVoiceReply(content, options, signal);
      signal.throwIfAborted();
      addReply(job, turn);
      if (selection.current === job.conversationId) void playReply(turn, true);
      return true;
    } catch (cause) {
      if (!signal.aborted) setError(inputError(cause));
      return false;
    } finally {
      finishTurn(job);
    }
  }

  async function beginRecording(source: "button" | "space" | "hands_free") {
    const job = beginTurn(source);
    if (!job) return;
    const { signal } = job.controller;
    const continuous = source === "hands_free";
    setHandsFree(continuous);
    try {
      const microphone = await openMicrophone(signal, (cause) => {
        if (active.current !== job) return;
        setError(inputError(cause));
        finishTurn(job);
      });
      job.conversationId = await history.ensure(conversation, signal);
      do {
        job.send = undefined;
        setActivity("connecting");
        let turn: VoiceReply;
        try {
          turn = await streamVoiceTurn(microphone, {
            voice, speed, conversation_id: job.conversationId, mode: continuous ? "hands_free" : "manual",
          }, signal, {
            ready(end) {
              job.send = end;
              setAnalyser(microphone.analyser);
              setActivity("recording");
            },
            processing() {
              job.send = null;
              if (!continuous) microphone.close();
              setAnalyser(null);
              setActivity("processing");
            },
            speechStarted() {
              if (continuous && player.current && !player.current.paused) pauseReply();
            },
            transcript(text, final) {
              setDraft({ conversationId: job.conversationId, text, final });
            },
          });
        } catch (cause) {
          if (!continuous || !(cause instanceof VoiceStreamError) || cause.code !== "no_speech") throw cause;
          setDraft(undefined);
          continue;
        }
        signal.throwIfAborted();
        addReply(job, turn);
        setActivity("idle");
        if (selection.current === job.conversationId) void playReply(turn, true);
      } while (continuous && !signal.aborted);

    } catch (cause) {
      if (!signal.aborted) setError(inputError(cause));
    } finally {
      finishTurn(job);
    }
  }

  function finishRecording(job: PendingTurn) {
    if (job.source === "hands_free") {
      finishTurn(job);
      return;
    }
    if (job.source === "file" || job.source === "text" || job.send === null) return;
    if (job.send) {
      job.send();
      job.send = null;
      setAnalyser(null);
      setActivity("processing");
    } else {
      finishTurn(job);
    }
  }

  const pressSpace = useEffectEvent((event: KeyboardEvent) => {
    const inControl = event.target instanceof Element && event.target.closest(
      "button, input, select, textarea, summary, a, dialog, [contenteditable]:not([contenteditable='false'])",
    );
    if (event.code !== "Space" || event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey || inControl) return;
    if (!active.current && !canStart) return;
    event.preventDefault();
    if (!event.repeat) void beginRecording("space");
  });

  const releaseSpace = useEffectEvent(() => {
    if (active.current?.source === "space") finishRecording(active.current);
  });

  useEffect(() => {
    const keyDown = (event: KeyboardEvent) => pressSpace(event);
    const blur = () => releaseSpace();
    const keyUp = (event: KeyboardEvent) => {
      if (event.code === "Space" && active.current?.source === "space") {
        event.preventDefault();
        releaseSpace();
      }
    };
    window.addEventListener("keydown", keyDown);
    window.addEventListener("keyup", keyUp);
    window.addEventListener("blur", blur);
    return () => {
      window.removeEventListener("keydown", keyDown);
      window.removeEventListener("keyup", keyUp);
      window.removeEventListener("blur", blur);
    };
  }, []);

  function selectConversation(id: string) {
    if (id !== selection.current) {
      if (active.current?.source === "hands_free") finishTurn(active.current);
      pauseReply();
    }
    history.select(id);
    conversationDrawer.current?.close();
  }

  function newConversation() {
    selectConversation(history.blank(active.current?.conversationId));
  }

  async function removeConversation() {
    if (active.current || deleting || !window.confirm("Delete this conversation and its saved transcript?")) return;
    setDeleting(true);
    pauseReply();
    try {
      await history.remove(selectedId);
    } catch (cause) {
      setError(inputError(cause));
    } finally {
      setDeleting(false);
    }
  }

  const sidebar = { conversations, selectedId, onSelect: selectConversation, onNew: newConversation };

  return (
    <div className="app-shell">
      <aside className="sidebar"><Sidebar {...sidebar} /></aside>
      <dialog className="conversation-drawer" ref={conversationDrawer} aria-label="Conversations">
        <Sidebar {...sidebar} onClose={() => conversationDrawer.current?.close()} />
      </dialog>

      <div className="workspace">
        <header className="workspace-header">
          <button
            type="button"
            className="icon-button open-conversations"
            aria-label="Open conversations"
            onClick={() => conversationDrawer.current?.showModal()}
          >
            <PanelLeft size={20} aria-hidden="true" />
          </button>
          <span className="workspace-title truncate">{conversationTitle(conversation)}</span>
          <div className="header-actions">
            {conversation.saved && (
              <button type="button" className="icon-button" aria-label="Delete conversation" title="Delete conversation"
                disabled={activity !== "idle" || handsFree || deleting} onClick={() => void removeConversation()}>
                <Trash2 size={17} aria-hidden="true" />
              </button>
            )}
            <ModelStatus health={health} />
            <ThemeToggle />
          </div>
        </header>

        <main className="console-content">
          <VoiceStage
            activity={activity}
            analyser={analyser}
            ready={ready}
            canStart={canStart}
            handsFree={handsFree}
            speaking={playingId !== null}
            onToggle={() => active.current ? finishRecording(active.current) : void beginRecording("button")}
          />

          <div className="voice-toolbar" role="group" aria-label="Voice controls">
            <input
              type="file"
              ref={fileInput}
              accept=".wav,audio/wav,audio/x-wav,audio/wave"
              aria-label="Select a WAV file"
              hidden
              onChange={(event) => {
                const file = event.currentTarget.files?.[0];
                event.currentTarget.value = "";
                if (file) void submitMessage(file);
              }}
            />
            <div className="flex flex-wrap items-center gap-x-3">
              <button
                type="button"
                className="upload-button"
                disabled={!canStart || activity !== "idle" || handsFree}
                onClick={() => fileInput.current?.click()}
                title="16 kHz mono, 16-bit PCM WAV up to 60 seconds"
              >
                <Upload size={16} aria-hidden="true" /> Upload WAV
              </button>
              <button
                type="button"
                className="hands-free-button"
                aria-pressed={handsFree}
                disabled={!handsFree && (!canStart || activity !== "idle")}
                onClick={() => {
                  if (active.current?.source === "hands_free") finishTurn(active.current);
                  else void beginRecording("hands_free");
                }}
              >
                <AudioLines size={16} aria-hidden="true" /> Hands-free
              </button>
            </div>
            <div className="voice-settings">
              <div className="voice-setting">
                <label htmlFor="voice-choice">Voice</label>
                <span className="select-wrap">
                  <select id="voice-choice" value={voice} disabled={handsFree} onChange={(event) => setVoice(event.currentTarget.value as Voice)}>
                    {Object.entries(VOICES).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                  </select>
                  <ChevronDown size={14} aria-hidden="true" />
                </span>
              </div>
              <div className="voice-setting">
                <label htmlFor="voice-speed">Speed</label>
                <span className="select-wrap">
                  <select id="voice-speed" value={speed} disabled={handsFree} onChange={(event) => setSpeed(Number(event.currentTarget.value))}>
                    {SPEEDS.map((value) => <option key={value} value={value}>{value}×</option>)}
                  </select>
                  <ChevronDown size={14} aria-hidden="true" />
                </span>
              </div>
            </div>
          </div>

          <TextComposer available={canUseText && activity === "idle" && !handsFree} onSend={submitMessage} />

          {error && (
            <div className="error-notice">
              <p role="alert">{error}</p>
              <button type="button" className="icon-button" aria-label="Dismiss error" onClick={() => setError("")}>
                <X size={16} aria-hidden="true" />
              </button>
            </div>
          )}

          <Transcript
            turns={conversation.turns}
            draft={draft?.conversationId === selectedId ? draft : undefined}
            playingId={playingId}
            playbackDisabled={activity !== "idle" && !(handsFree && activity === "recording")}
            onPlayback={(turn) => {
              if (playingId === turn.turn_id) pauseReply();
              else void playReply(turn);
            }}
          />
          <audio
            ref={player}
            preload="none"
            onPlaying={() => setPlayingId(playbackSource.current?.id ?? null)}
            onPause={(event) => { if (event.currentTarget.paused) setPlayingId(null); }}
            onEnded={() => setPlayingId(null)}
          />
        </main>
      </div>
    </div>
  );
}
