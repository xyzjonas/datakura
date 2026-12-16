import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useQuasarClipboard } from '../use-quasar-clipboard'

const mocks = vi.hoisted(() => ({ notify: vi.fn() }))

vi.mock('quasar', async (importOriginal) => ({
  ...(await importOriginal<typeof import('quasar')>()),
  useQuasar: () => ({ notify: mocks.notify }),
}))

const setClipboard = (value: unknown) =>
  Object.defineProperty(navigator, 'clipboard', { value, configurable: true })

describe('useQuasarClipboard', () => {
  let execCommand: ReturnType<typeof vi.fn>

  beforeEach(() => {
    mocks.notify.mockReset()
    execCommand = vi.fn(() => true)
    Object.defineProperty(document, 'execCommand', { value: execCommand, configurable: true })
  })

  afterEach(() => {
    setClipboard(undefined)
  })

  it('uses the clipboard API when available', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    setClipboard({ writeText })

    const ok = await useQuasarClipboard().copy('8590001234567')

    expect(ok).toBe(true)
    expect(writeText).toHaveBeenCalledWith('8590001234567')
    expect(execCommand).not.toHaveBeenCalled()
    expect(mocks.notify).toHaveBeenCalledWith(
      expect.objectContaining({ type: 'positive', message: '8590001234567' }),
    )
  })

  it('falls back to execCommand when the clipboard API is missing', async () => {
    setClipboard(undefined)
    let copied = ''
    execCommand.mockImplementation(() => {
      copied = (document.querySelector('textarea') as HTMLTextAreaElement).value
      return true
    })

    const ok = await useQuasarClipboard().copy('ABC-123')

    expect(ok).toBe(true)
    expect(copied).toBe('ABC-123')
    expect(document.querySelector('textarea')).toBeNull()
    expect(mocks.notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'positive' }))
  })

  it('falls back to execCommand when the clipboard API rejects', async () => {
    setClipboard({ writeText: vi.fn().mockRejectedValue(new Error('denied')) })

    const ok = await useQuasarClipboard().copy('XYZ')

    expect(ok).toBe(true)
    expect(execCommand).toHaveBeenCalledWith('copy')
  })

  it.each([
    ['execCommand returns false', () => execCommand.mockReturnValue(false)],
    [
      'execCommand throws',
      () =>
        execCommand.mockImplementation(() => {
          throw new Error('nope')
        }),
    ],
  ])('notifies negative when everything fails (%s)', async (_name, arrange) => {
    setClipboard({ writeText: vi.fn().mockRejectedValue(new Error('denied')) })
    arrange()

    const ok = await useQuasarClipboard().copy('XYZ')

    expect(ok).toBe(false)
    expect(document.querySelector('textarea')).toBeNull()
    expect(mocks.notify).toHaveBeenCalledTimes(1)
    expect(mocks.notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'negative' }))
  })

  it('handles an empty string', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    setClipboard({ writeText })

    expect(await useQuasarClipboard().copy('')).toBe(true)
    expect(writeText).toHaveBeenCalledWith('')
  })
})
