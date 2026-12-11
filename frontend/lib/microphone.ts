export interface Microphone {
  analyser: AnalyserNode;
  resume: (onPacket: (packet: ArrayBuffer) => void) => void;
  pause: () => void;
  finish: () => Promise<void>;
  close: () => void;
}

export async function openMicrophone(signal: AbortSignal, onError: (error: Error) => void): Promise<Microphone> {
  if (!navigator.mediaDevices?.getUserMedia || !window.AudioContext || !window.AudioWorkletNode) {
    throw new Error("Microphone recording needs a supported browser on localhost. You can also upload a WAV.");
  }

  const context = new AudioContext();
  let stream: MediaStream | undefined;
  let worklet: AudioWorkletNode | undefined;
  let closed = false;
  let onPacket: ((packet: ArrayBuffer) => void) | undefined;
  let finish: ((error?: Error) => void) | undefined;
  const close = () => {
    if (closed) return;
    closed = true;
    signal.removeEventListener("abort", close);
    onPacket = undefined;
    finish?.(new Error("Microphone closed."));
    stream?.getTracks().forEach((track) => track.stop());
    worklet?.port.close();
    if (context.state !== "closed") void context.close().catch(() => undefined);
  };

  signal.addEventListener("abort", close, { once: true });
  try {
    await context.resume();
    signal.throwIfAborted();
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
    });
    signal.throwIfAborted();
    await context.audioWorklet.addModule("/pcm-capture.js");
    signal.throwIfAborted();

    const input = context.createMediaStreamSource(stream);
    const analyser = context.createAnalyser();
    analyser.fftSize = 256;
    const capture = new AudioWorkletNode(context, "pcm-capture", {
      channelCount: 1,
      channelCountMode: "explicit",
    });
    worklet = capture;
    capture.port.onmessage = ({ data }: MessageEvent<ArrayBuffer | "finished">) => {
      if (data === "finished") finish?.();
      else onPacket?.(data);
    };
    capture.onprocessorerror = () => onError(new Error("Microphone capture stopped unexpectedly. Try again."));
    stream.getAudioTracks()[0].addEventListener("ended", () => {
      if (!signal.aborted) onError(new Error("The microphone disconnected. Select a microphone and try again."));
    }, { once: true });

    // The worklet outputs silence. Connecting it keeps the input graph running.
    input.connect(analyser).connect(capture).connect(context.destination);
    return {
      analyser,
      resume(callback) {
        onPacket = callback;
        capture.port.postMessage("resume");
      },
      pause() {
        onPacket = undefined;
        if (!closed) capture.port.postMessage("pause");
      },
      finish: () => new Promise<void>((resolve, reject) => {
        const timeout = setTimeout(() => finish?.(new Error("Recording could not finish. Try again.")), 2000);
        finish = (error) => {
          clearTimeout(timeout);
          finish = undefined;
          onPacket = undefined;
          if (error) reject(error);
          else resolve();
        };
        capture.port.postMessage("finish");
      }),
      close,
    };
  } catch (error) {
    close();
    // Permission can resolve after an abort has already closed the context.
    stream?.getTracks().forEach((track) => track.stop());
    throw error;
  }
}
