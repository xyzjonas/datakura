import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { usePdfJob } from '@/composables/use-pdf-job'

const mocks = vi.hoisted(() => ({ start: vi.fn(), get: vi.fn(), notify: vi.fn() }))

vi.mock('@/client', () => ({
  warehouseApiRoutesPdfJobsStartPdfJob: mocks.start,
  warehouseApiRoutesPdfJobsGetPdfJob: mocks.get,
}))
vi.mock('@/composables/use-api', () => ({
  useApi: () => ({ onResponse: (response: { data?: unknown }) => response.data }),
}))
vi.mock('quasar', async (importOriginal) => ({
  ...(await importOriginal<typeof import('quasar')>()),
  useQuasar: () => ({ notify: mocks.notify }),
}))

const params = { kind: 'invoice', record_code: 'F1' } as const
const status = (state: string, extra = {}) => ({ data: { data: { state, ...extra } } })

describe('usePdfJob', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    vi.clearAllMocks()
    mocks.start.mockResolvedValue({ data: { data: { job_id: 'j1' } } })
  })
  afterEach(() => vi.useRealTimers())

  it('polls until the job succeeded and resolves with the url', async () => {
    mocks.get
      .mockResolvedValueOnce(status('pending'))
      .mockResolvedValueOnce(status('running'))
      .mockResolvedValueOnce(status('succeeded', { url: 'http://x/media/a.pdf' }))
    const { renderPdf, rendering } = usePdfJob()

    const result = renderPdf(params)
    expect(rendering.value).toBe(true)
    await vi.advanceTimersByTimeAsync(2000)

    await expect(result).resolves.toContain('/media/a.pdf')
    expect(mocks.get).toHaveBeenCalledTimes(3)
    expect(mocks.get).toHaveBeenCalledWith({ path: { job_id: 'j1' } })
    expect(rendering.value).toBe(false)
  })

  it('notifies about a failed job', async () => {
    mocks.get.mockResolvedValue(status('failed', { error: 'weasy died' }))
    const result = usePdfJob().renderPdf(params)
    await vi.advanceTimersByTimeAsync(600)

    await expect(result).resolves.toBeNull()
    expect(mocks.notify).toHaveBeenCalledWith(
      expect.objectContaining({ type: 'negative', message: 'weasy died' }),
    )
  })

  it('gives up after the timeout', async () => {
    mocks.get.mockResolvedValue(status('running'))
    const result = usePdfJob().renderPdf(params)
    await vi.advanceTimersByTimeAsync(170_000)

    await expect(result).resolves.toBeNull()
    expect(mocks.notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'negative' }))
  })

  it('returns null when the job cannot be started', async () => {
    mocks.start.mockResolvedValue({ error: 'nope' })

    await expect(usePdfJob().renderPdf(params)).resolves.toBeNull()
    expect(mocks.get).not.toHaveBeenCalled()
  })
})
