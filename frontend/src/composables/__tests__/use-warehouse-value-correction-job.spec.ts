import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope } from 'vue'

import {
  POLL_INTERVAL_MS,
  useWarehouseValueCorrectionJob,
} from '@/composables/use-warehouse-value-correction-job'

const mocks = vi.hoisted(() => ({
  preview: vi.fn(),
  start: vi.fn(),
  getJob: vi.fn(),
  onResponse: vi.fn(),
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesWarehouseValueCorrectionPreviewWarehouseValueCorrection: mocks.preview,
  warehouseApiRoutesWarehouseValueCorrectionStartWarehouseValueCorrection: mocks.start,
  warehouseApiRoutesWarehouseValueCorrectionGetWarehouseValueCorrectionJob: mocks.getJob,
}))

vi.mock('@/composables/use-api', () => ({
  useApi: () => ({ onResponse: mocks.onResponse }),
}))

const JOB_ID = '5c1e3c6e-9b7e-4c3a-8f57-1c2f7c9a0e11'

const job = (overrides: Record<string, unknown> = {}) => ({
  data: { data: { job_id: JOB_ID, state: 'running', percent: 10, ...overrides } },
})

const tick = (ms = POLL_INTERVAL_MS) => vi.advanceTimersByTimeAsync(ms)

const setup = () => {
  const scope = effectScope()
  return { scope, api: scope.run(() => useWarehouseValueCorrectionJob())! }
}

describe('useWarehouseValueCorrectionJob', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    Object.values(mocks).forEach((mock) => mock.mockReset())
    mocks.onResponse.mockImplementation((response: { data?: unknown }) => response.data)
    mocks.start.mockResolvedValue({ data: { data: { job_id: JOB_ID } } })
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('loads the preview for the target', async () => {
    mocks.preview.mockResolvedValue({ data: { data: { target_value: '800.00' } } })
    const { api, scope } = setup()

    await api.loadPreview(800)

    expect(mocks.preview).toHaveBeenCalledWith({ body: { target_value: '800' } })
    expect(api.preview.value).toEqual({ target_value: '800.00' })
    scope.stop()
  })

  it('drops the previous preview when the new one fails', async () => {
    mocks.preview.mockResolvedValueOnce({ data: { data: { target_value: '800.00' } } })
    mocks.preview.mockResolvedValueOnce({ data: undefined })
    const { api, scope } = setup()

    await api.loadPreview(800)
    await api.loadPreview(900)

    expect(api.preview.value).toBeNull()
    scope.stop()
  })

  it('ignores a stale preview response', async () => {
    let resolveFirst: (value: unknown) => void = () => {}
    mocks.preview.mockReturnValueOnce(new Promise((resolve) => (resolveFirst = resolve)))
    mocks.preview.mockResolvedValueOnce({ data: { data: { target_value: '900.00' } } })
    const { api, scope } = setup()

    const first = api.loadPreview(800)
    await api.loadPreview(900)
    resolveFirst({ data: { data: { target_value: '800.00' } } })
    await first

    expect(api.preview.value).toEqual({ target_value: '900.00' })
    scope.stop()
  })

  it('starts the job and polls until it succeeds', async () => {
    mocks.getJob.mockResolvedValueOnce(job()).mockResolvedValueOnce(job({ state: 'succeeded' }))
    const { api, scope } = setup()

    expect(await api.start(800)).toBe(true)
    expect(mocks.start).toHaveBeenCalledWith({ body: { target_value: '800' } })
    expect(api.running.value).toBe(true)
    await tick(0)
    expect(api.status.value?.state).toBe('running')
    await tick()
    expect(api.status.value?.state).toBe('succeeded')
    expect(api.running.value).toBe(false)
    await tick(POLL_INTERVAL_MS * 3)
    expect(mocks.getJob).toHaveBeenCalledTimes(2)
    scope.stop()
  })

  it('does not poll when the job could not be started', async () => {
    mocks.start.mockResolvedValue({ data: undefined })
    const { api, scope } = setup()

    expect(await api.start(800)).toBe(false)
    await tick(POLL_INTERVAL_MS * 2)

    expect(mocks.getJob).not.toHaveBeenCalled()
    expect(api.status.value).toBeNull()
    scope.stop()
  })

  it('gives up after repeated polling errors', async () => {
    mocks.getJob.mockResolvedValue({ data: undefined })
    const { api, scope } = setup()

    await api.start(800)
    await tick(0)
    await tick()
    await tick()

    expect(api.status.value?.state).toBe('failed')
    expect(api.running.value).toBe(false)
    scope.stop()
  })

  it('stops polling after reset', async () => {
    mocks.getJob.mockResolvedValue(job())
    const { api, scope } = setup()

    await api.start(800)
    await tick(0)
    api.reset()
    await tick(POLL_INTERVAL_MS * 3)

    expect(mocks.getJob).toHaveBeenCalledTimes(1)
    expect(api.status.value).toBeNull()
    scope.stop()
  })
})
