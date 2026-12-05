import { afterEach, describe, expect, it, vi } from 'vitest'
import { useBeep } from '../use-beep'

const fakeContext = () => {
  const osc = { type: '', frequency: { value: 0 }, connect: vi.fn(), start: vi.fn(), stop: vi.fn() }
  const gain = { gain: { value: 0 }, connect: vi.fn() }
  osc.connect.mockReturnValue(gain)
  const ctx = {
    state: 'running',
    currentTime: 1,
    destination: {},
    resume: vi.fn(),
    createOscillator: () => osc,
    createGain: () => gain,
  }
  return { osc, ctx }
}

describe('useBeep', () => {
  afterEach(() => vi.unstubAllGlobals())

  it.each([
    { kind: 'ok' as const, freq: 880 },
    { kind: 'error' as const, freq: 220 },
  ])('plays a $freq Hz tone for "$kind"', async ({ kind, freq }) => {
    vi.resetModules()
    const { osc, ctx } = fakeContext()
    vi.stubGlobal(
      'AudioContext',
      vi.fn(() => ctx),
    )
    window.AudioContext = globalThis.AudioContext
    const { useBeep: fresh } = await import('../use-beep')
    fresh().beep(kind)
    expect(osc.frequency.value).toBe(freq)
    expect(osc.start).toHaveBeenCalled()
    expect(osc.stop).toHaveBeenCalled()
  })

  it('stays silent without audio support', () => {
    vi.stubGlobal('AudioContext', undefined)
    window.AudioContext = undefined as unknown as typeof AudioContext
    expect(() => useBeep().beep('ok')).not.toThrow()
  })
})
