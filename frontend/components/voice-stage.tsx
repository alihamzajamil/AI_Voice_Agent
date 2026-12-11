import { LoaderCircle, Mic, Square, X } from "lucide-react";
import { useEffect, useRef, type CSSProperties } from "react";

const WAVE_SHAPE = [
  0.06, 0.07, 0.12, 0.17, 0.13, 0.09, 0.15, 0.23, 0.38, 0.32, 0.19, 0.14,
  0.26, 0.42, 0.55, 0.40, 0.31, 0.20, 0.36, 0.56, 0.73, 0.51, 0.36, 0.57,
  0.82, 1.00, 0.78, 0.50, 0.69, 0.88, 0.66, 0.38, 0.23, 0.34, 0.51, 0.60,
  0.41, 0.25, 0.15, 0.23, 0.36, 0.31, 0.17, 0.11, 0.19, 0.23, 0.14, 0.09,
  0.12, 0.07, 0.06,
];

function Waveform({ analyser }: { analyser: AnalyserNode | null }) {
  const element = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!analyser || !element.current) return;
    const bars = Array.from(element.current.children) as HTMLElement[];
    const bins = new Uint8Array(analyser.frequencyBinCount);
    const interval = matchMedia("(prefers-reduced-motion: reduce)").matches ? 140 : 34;
    let frame: number;
    let lastDraw = 0;
    const draw = (now: number) => {
      if (now - lastDraw >= interval) {
        analyser.getByteFrequencyData(bins);
        bars.forEach((bar, index) => {
          const distance = Math.abs(index - (bars.length - 1) / 2);
          const strength = bins[2 + Math.round(distance * 1.7)] / 255;
          const level = Math.max(0.05, strength ** 2 * (1 - distance / bars.length));
          bar.style.setProperty("--live-height", level.toFixed(3));
        });
        lastDraw = now;
      }
      frame = requestAnimationFrame(draw);
    };
    frame = requestAnimationFrame(draw);
    return () => {
      cancelAnimationFrame(frame);
      bars.forEach((bar) => bar.style.removeProperty("--live-height"));
    };
  }, [analyser]);

  return (
    <div className="waveform" ref={element} aria-hidden="true">
      {WAVE_SHAPE.map((height, index) => (
        <span key={index} style={{ "--height": height, "--wave-delay": `${index * -32}ms` } as CSSProperties} />
      ))}
    </div>
  );
}

export type Activity = "idle" | "permission" | "connecting" | "recording" | "processing";

interface VoiceStageProps {
  activity: Activity;
  analyser: AnalyserNode | null;
  canStart: boolean;
  handsFree: boolean;
  speaking: boolean;
  ready: boolean;
  onToggle: () => void;
}

export function VoiceStage({ activity, analyser, canStart, handsFree, speaking, ready, onToggle }: VoiceStageProps) {
  const manualRecording = activity === "recording" && !handsFree;
  const state = speaking && (activity === "idle" || (handsFree && (activity === "connecting" || activity === "recording")))
    ? "speaking" : activity;
  const { heading, label, Icon } = {
    idle: { heading: "Ready to talk", label: "Start recording", Icon: Mic },
    permission: { heading: "Opening microphone", label: "Cancel microphone request", Icon: X },
    connecting: { heading: "Connecting audio", label: "Cancel recording", Icon: X },
    recording: { heading: "Listening", label: "Send recording", Icon: Square },
    processing: { heading: "Processing your turn", label: "Processing recording", Icon: LoaderCircle },
    speaking: { heading: "Speaking", label: "Start recording", Icon: Mic },
  }[state];

  return (
    <section className="voice-stage" data-activity={state} aria-labelledby="voice-heading">
      <h1 id="voice-heading" aria-live="polite">
        {state === "idle" && !ready ? "Local voice assistant" : heading}
      </h1>
      <Waveform analyser={analyser} />
      <div className="mic-ring">
        <button
          type="button"
          className={manualRecording ? "mic-button mic-button-send" : "mic-button"}
          aria-label={handsFree ? "Stop hands-free" : label}
          aria-describedby="voice-instruction"
          disabled={!handsFree && (activity === "processing" || (activity === "idle" && !canStart))}
          onClick={onToggle}
        >
          {handsFree ? <Square size={21} aria-hidden="true" /> : <Icon size={28} strokeWidth={1.7} aria-hidden="true" />}
          {manualRecording && <span aria-hidden="true">Send</span>}
        </button>
      </div>
      <div className="voice-instruction" id="voice-instruction">
        {handsFree && state === "speaking" ? (
          <span>Speak to interrupt</span>
        ) : activity === "recording" ? (
          <span>{handsFree ? "Pause after speaking to send" : "Click Send when you finish speaking"}</span>
        ) : activity === "permission" ? (
          <span>Allow microphone access in your browser</span>
        ) : activity === "processing" ? (
          <span>Preparing a spoken reply</span>
        ) : activity === "connecting" ? (
          <span>Opening the local audio stream</span>
        ) : !ready ? (
          <span>Check model status to get started</span>
        ) : !canStart ? (
          <span>A voice turn is in progress</span>
        ) : (
          <>
            <span className="desktop-hint">Click the mic or hold <kbd>Space</kbd> to talk</span>
            <span className="touch-hint">Tap the microphone to talk</span>
          </>
        )}
      </div>
    </section>
  );
}
