export type BeepKind = 'ok' | 'error'

const TONES: Record<BeepKind, { freq: number; ms: number }> = {
  ok: { freq: 880, ms: 120 },
  error: { freq: 220, ms: 400 },
}

let ctx: AudioContext | null = null

/**
 * Short feedback beeps from a WebAudio oscillator (no assets). The browser needs a prior
 * user gesture before it plays any sound; failures (no audio support) are silent.
 */
export const useBeep = () => {
  const beep = (kind: BeepKind) => {
    try {
      const Ctor = window.AudioContext
      if (!Ctor) return
      ctx ??= new Ctor()
      if (ctx.state === 'suspended') void ctx.resume()
      const { freq, ms } = TONES[kind]
      const osc = ctx.createOscillator()
      const gain = ctx.createGain()
      osc.type = kind === 'ok' ? 'sine' : 'square'
      osc.frequency.value = freq
      gain.gain.value = 0.2
      osc.connect(gain).connect(ctx.destination)
      osc.start()
      osc.stop(ctx.currentTime + ms / 1000)
    } catch {
      // audio is only feedback - never break the flow
    }
  }
  return { beep }
}
