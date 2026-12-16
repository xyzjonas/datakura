import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { MAX_POLLS, POLL_INTERVAL_MS, useEmailJobWatcher } from '@/composables/use-email-job-watcher'

const mocks = vi.hoisted(() => ({
  getJob: vi.fn(),
  notify: vi.fn(),
}))

vi.mock('@/client', () => ({ warehouseApiRoutesEmailGetEmailJob: mocks.getJob }))
vi.mock('@/composables/use-api', () => ({
  useApi: () => ({ onResponse: (response: { data?: unknown }) => response.data }),
}))
vi.mock('quasar', () => ({ useQuasar: () => ({ notify: mocks.notify }) }))

const job = (state: string, error?: string) => ({ data: { data: { job_id: 'j', state, error } } })

describe('useEmailJobWatcher', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    mocks.getJob.mockReset()
    mocks.notify.mockReset()
  })
  afterEach(() => vi.useRealTimers())

  it('polls until the job succeeds, then toasts success', async () => {
    mocks.getJob
      .mockResolvedValueOnce(job('pending'))
      .mockResolvedValueOnce(job('running'))
      .mockResolvedValueOnce(job('succeeded'))

    const result = useEmailJobWatcher().watchEmailJob('j')
    await vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS * 3)

    expect(await result).toBe(true)
    expect(mocks.getJob).toHaveBeenCalledTimes(3)
    expect(mocks.getJob).toHaveBeenCalledWith({ path: { job_id: 'j' } })
    expect(mocks.notify).toHaveBeenCalledOnce()
    expect(mocks.notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'positive' }))
  })

  it('toasts the error when the job fails', async () => {
    mocks.getJob.mockResolvedValue(job('failed', 'SMTP refused'))

    const result = await useEmailJobWatcher().watchEmailJob('j')

    expect(result).toBe(false)
    expect(mocks.notify).toHaveBeenCalledWith(
      expect.objectContaining({ type: 'negative', caption: 'SMTP refused' }),
    )
  })

  it('keeps polling over failed status requests', async () => {
    mocks.getJob.mockResolvedValueOnce({}).mockResolvedValueOnce(job('succeeded'))

    const result = useEmailJobWatcher().watchEmailJob('j')
    await vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS * 2)

    expect(await result).toBe(true)
  })

  it('gives up with a warning when the job never finishes', async () => {
    mocks.getJob.mockResolvedValue(job('pending'))

    const result = useEmailJobWatcher().watchEmailJob('j')
    await vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS * MAX_POLLS)

    expect(await result).toBe(false)
    expect(mocks.getJob).toHaveBeenCalledTimes(MAX_POLLS)
    expect(mocks.notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'warning' }))
  })
})
