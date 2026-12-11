import { ChevronDown, FileText, Pause, Play } from "lucide-react";

import type { ConversationTurn } from "../types/voice";

interface TranscriptProps {
  turns: ConversationTurn[];
  draft?: { text: string; final: boolean };
  playingId: string | null;
  playbackDisabled: boolean;
  onPlayback: (turn: ConversationTurn) => void;
}

export function Transcript({ turns, draft, playingId, playbackDisabled, onPlayback }: TranscriptProps) {
  return (
    <section className="transcript" aria-labelledby="transcript-heading">
      <h2 id="transcript-heading"><FileText size={17} aria-hidden="true" /> Transcript</h2>
      {turns.length === 0 && !draft ? (
        <p className="empty-transcript">Your words and the assistant’s replies will appear here.</p>
      ) : (
        <ol className="turns" aria-live="polite" aria-relevant="additions">
          {turns.map((turn) => {
            const playing = playingId === turn.turn_id;
            const timings = turn.latency_ms;
            const PlaybackIcon = playing ? Pause : Play;
            return (
              <li key={turn.turn_id} className="turn">
                <div className="message">
                  <span className="message-author">You</span>
                  <p>{turn.transcript}</p>
                </div>
                <div className="message">
                  <span className="message-author">Assistant</span>
                  <p>{turn.reply}</p>
                </div>
                <div className="reply-tools">
                  {turn.audio && <button
                    type="button"
                    className="playback-button"
                    aria-label={playing ? "Pause reply" : "Play reply"}
                    disabled={playbackDisabled}
                    onClick={() => onPlayback(turn)}
                  >
                    <PlaybackIcon size={15} aria-hidden="true" />
                    {playing ? "Pause" : "Play"}
                  </button>}
                  <details className="timing-details">
                    <summary aria-label="Response timing">
                      {(timings.total / 1000).toFixed(2)} s
                      <ChevronDown size={14} aria-hidden="true" />
                    </summary>
                    <dl>
                      {timings.transcription > 0 && <div><dt>Transcription</dt><dd>{Math.round(timings.transcription)} ms</dd></div>}
                      <div><dt>Generation</dt><dd>{Math.round(timings.generation)} ms</dd></div>
                      <div><dt>Synthesis</dt><dd>{Math.round(timings.synthesis)} ms</dd></div>
                      {turn.audio && <div><dt>Speech engine</dt><dd>{turn.audio.engine === "kokoro" ? "Kokoro" : "Piper"}</dd></div>}
                      {!!turn.tools?.length && (
                        <div><dt>Tools used</dt><dd>{turn.tools.map((tool) => tool === "calculate" ? "Calculator" : "Local clock").join(", ")}</dd></div>
                      )}
                    </dl>
                  </details>
                </div>
              </li>
            );
          })}
        </ol>
      )}
      {draft && (
        <div className="turn message live-transcript" aria-live={draft.final ? "polite" : "off"}>
          <span className="message-author">{draft.final ? "You" : "Live draft"}</span>
          <p>{draft.text}</p>
        </div>
      )}
    </section>
  );
}
