export type BeepKind = 'ok' | 'error'

const TONES: Record<BeepKind, { frequency: number; duration: number }> = {
  ok: { frequency: 1200, duration: 0.12 },
  error: { frequency: 220, duration: 0.4 },
}

let context: AudioContext | null = null

/** Short WebAudio tone (no assets). Silent no-op where audio is unavailable or blocked. */
export const useBeep = () => {
  const beep = (kind: BeepKind) => {
    try {
      const AudioCtx = window.AudioContext
      if (!AudioCtx) return
      context ??= new AudioCtx()
      if (context.state === 'suspended') void context.resume()
      const { frequency, duration } = TONES[kind]
      const oscillator = context.createOscillator()
      const gain = context.createGain()
      oscillator.type = kind === 'ok' ? 'sine' : 'square'
      oscillator.frequency.value = frequency
      gain.gain.value = 0.2
      oscillator.connect(gain).connect(context.destination)
      oscillator.start()
      oscillator.stop(context.currentTime + duration)
    } catch {
      // audio is a nicety, never break the scan flow
    }
  }
  return { beep }
}
