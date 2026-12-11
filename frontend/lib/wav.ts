const MAX_WAV_BYTES = 16_000 * 60 * 2 + 64 * 1024;

export async function checkWavFile(file: File) {
  if (file.size > MAX_WAV_BYTES) {
    throw new Error("Choose a 16 kHz mono PCM WAV up to 60 seconds long.");
  }
  const header = new DataView(await file.slice(0, 12).arrayBuffer());
  if (
    header.byteLength < 12 ||
    header.getUint32(0) !== 0x52494646 || // RIFF
    header.getUint32(8) !== 0x57415645 // WAVE
  ) {
    throw new Error("Choose a 16-bit PCM WAV recorded at 16 kHz in mono.");
  }
}
