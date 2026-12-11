/* global AudioWorkletProcessor, registerProcessor, sampleRate */

const OUTPUT_RATE = 16000;
const FRAME_SAMPLES = 512;
const PACKET_SAMPLES = FRAME_SAMPLES * 2;

class PcmCapture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ratio = sampleRate / OUTPUT_RATE;
    this.reset();
    this.active = false;
    this.port.onmessage = ({ data }) => {
      if (data === "finish") {
        if (this.length) {
          const padded = Math.ceil(this.length / FRAME_SAMPLES) * FRAME_SAMPLES;
          this.send(padded);
        }
        this.port.postMessage("finished");
      }
      this.active = data === "resume";
      this.reset();
    };
  }

  reset() {
    this.packet = new DataView(new ArrayBuffer(PACKET_SAMPLES * 2));
    this.length = 0;
    this.remaining = this.ratio;
    this.sum = 0;
  }

  send(samples) {
    const buffer = samples === PACKET_SAMPLES ? this.packet.buffer : this.packet.buffer.slice(0, samples * 2);
    this.port.postMessage(buffer, [buffer]);
    this.packet = new DataView(new ArrayBuffer(PACKET_SAMPLES * 2));
    this.length = 0;
  }

  process(inputs) {
    const channel = inputs[0]?.[0];
    if (!this.active || !channel) return true;

    // Average the input interval covered by each 16 kHz sample, including fractional edges.
    for (const sample of channel) {
      let available = 1;
      while (available > 1e-8) {
        const weight = Math.min(available, this.remaining);
        this.sum += sample * weight;
        this.remaining -= weight;
        available -= weight;
        if (this.remaining <= 1e-8) {
          const value = Math.max(-1, Math.min(1, this.sum / this.ratio));
          this.packet.setInt16(this.length * 2, value * (value < 0 ? 32768 : 32767), true);
          this.length += 1;
          this.remaining = this.ratio;
          this.sum = 0;
          if (this.length === PACKET_SAMPLES) this.send(PACKET_SAMPLES);
        }
      }
    }
    return true;
  }
}

registerProcessor("pcm-capture", PcmCapture);
