// Microphone recording. Returns the raw MediaRecorder blob; convert with toWav() before uploading.

export interface Recording {
  /** performance.now() when the recorder actually started capturing. */
  readonly startedAt: number
  stop(): Promise<Blob>
  /** 0–1 input level, for a meter. */
  level(): number
  cancel(): void
}

export async function startRecording(): Promise<Recording> {
  if (!navigator.mediaDevices?.getUserMedia) throw new Error('This browser cannot record audio.')
  let stream: MediaStream
  try {
    // Echo cancellation and noise suppression mangle sung pitches; turn them off.
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
    })
  } catch {
    throw new Error('Microphone access was blocked. Allow it in the address bar and try again.')
  }

  const meterContext = new AudioContext()
  const analyser = meterContext.createAnalyser()
  analyser.fftSize = 512
  meterContext.createMediaStreamSource(stream).connect(analyser)
  const samples = new Float32Array(analyser.fftSize)

  const recorder = new MediaRecorder(stream)
  const chunks: Blob[] = []
  recorder.addEventListener('dataavailable', (event) => chunks.push(event.data))

  const startedAt = await new Promise<number>((resolve) => {
    recorder.addEventListener('start', () => resolve(performance.now()), { once: true })
    recorder.start()
  })

  function release() {
    stream.getTracks().forEach((track) => track.stop())
    void meterContext.close()
  }

  return {
    startedAt,
    stop() {
      return new Promise<Blob>((resolve) => {
        recorder.addEventListener(
          'stop',
          () => {
            release()
            resolve(new Blob(chunks, { type: recorder.mimeType }))
          },
          { once: true },
        )
        recorder.stop()
      })
    },
    level() {
      analyser.getFloatTimeDomainData(samples)
      let peak = 0
      for (const s of samples) peak = Math.max(peak, Math.abs(s))
      return Math.min(1, peak * 1.5)
    },
    cancel() {
      if (recorder.state !== 'inactive') recorder.stop()
      release()
    },
  }
}
