// Browser recordings are WebM/Opus, which the transcriber can't decode.
// Convert to mono 16-bit PCM WAV at 22 050 Hz (Basic Pitch's own rate) – see docs/note-format.md.

export const WAV_SAMPLE_RATE = 22050

/** Encodes mono float samples (−1…1) as a 16-bit PCM WAV file. */
export function encodeWav(samples: Float32Array, sampleRate: number): ArrayBuffer {
  const buffer = new ArrayBuffer(44 + samples.length * 2)
  const view = new DataView(buffer)
  const writeAscii = (offset: number, text: string) => {
    for (let i = 0; i < text.length; i++) view.setUint8(offset + i, text.charCodeAt(i))
  }
  writeAscii(0, 'RIFF')
  view.setUint32(4, 36 + samples.length * 2, true)
  writeAscii(8, 'WAVE')
  writeAscii(12, 'fmt ')
  view.setUint32(16, 16, true) // fmt chunk size
  view.setUint16(20, 1, true) // PCM
  view.setUint16(22, 1, true) // mono
  view.setUint32(24, sampleRate, true)
  view.setUint32(28, sampleRate * 2, true) // byte rate
  view.setUint16(32, 2, true) // block align
  view.setUint16(34, 16, true) // bits per sample
  writeAscii(36, 'data')
  view.setUint32(40, samples.length * 2, true)
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]))
    view.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true)
  }
  return buffer
}

/** Decodes any audio the browser can play, mixes to mono, resamples, and returns a WAV blob. */
export async function toWav(audio: Blob): Promise<Blob> {
  const context = new AudioContext()
  let decoded: AudioBuffer
  try {
    decoded = await context.decodeAudioData(await audio.arrayBuffer())
  } finally {
    void context.close()
  }
  const length = Math.max(1, Math.ceil(decoded.duration * WAV_SAMPLE_RATE))
  const offline = new OfflineAudioContext(1, length, WAV_SAMPLE_RATE)
  const source = offline.createBufferSource()
  source.buffer = decoded // a 1-channel destination down-mixes automatically
  source.connect(offline.destination)
  source.start()
  const rendered = await offline.startRendering()
  return new Blob([encodeWav(rendered.getChannelData(0), WAV_SAMPLE_RATE)], { type: 'audio/wav' })
}

const ACCEPTED = /\.(wav|mp3|ogg|flac)$/i

/** Uploaded files the API accepts go as they are; anything else (m4a, webm…) is converted. */
export async function prepareUpload(file: File): Promise<{ blob: Blob; name: string }> {
  if (ACCEPTED.test(file.name)) return { blob: file, name: file.name }
  return { blob: await toWav(file), name: file.name.replace(/\.[^.]*$/, '') + '.wav' }
}
