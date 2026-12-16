import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope } from 'vue'

import { POLL_INTERVAL_MS, useProductBasePriceJob } from '@/composables/use-product-base-price-job'

const mocks = vi.hoisted(() => ({
  preview: vi.fn(),
  start: vi.fn(),
  getJob: vi.fn(),
  onResponse: vi.fn(),
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesProductPreviewBasePriceRecalculation: mocks.preview,
  warehouseApiRoutesProductStartBasePriceRecalculation: mocks.start,
  warehouseApiRoutesProductGetBasePriceRecalculationJob: mocks.getJob,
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
  return { scope, api: scope.run(() => useProductBasePriceJob())! }
}

describe('useProductBasePriceJob', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    Object.values(mocks).forEach((mock) => mock.mockReset())
    mocks.onResponse.mockImplementation((response: { data?: unknown }) => response.data)
    mocks.start.mockResolvedValue({ data: { data: { job_id: JOB_ID } } })
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('loads the preview with the filters and an optional coefficient', async () => {
    mocks.preview.mockResolvedValue({ data: { data: { count: 3, coefficient: 1.5 } } })
    const { api, scope } = setup()

    const data = await api.loadPreview({ search_term: 'bolt' })
    await api.loadPreview({ search_term: 'bolt' }, 2)

    expect(data).toEqual({ count: 3, coefficient: 1.5 })
    expect(mocks.preview).toHaveBeenNthCalledWith(1, {
      body: { search_term: 'bolt', coefficient: null },
    })
    expect(mocks.preview).toHaveBeenNthCalledWith(2, {
      body: { search_term: 'bolt', coefficient: 2 },
    })
    scope.stop()
  })

  it('keeps the last preview when a request fails', async () => {
    mocks.preview.mockResolvedValue({ data: { data: { count: 3, coefficient: 1.5 } } })
    const { api, scope } = setup()
    await api.loadPreview({})
    mocks.onResponse.mockReturnValue(undefined)

    await expect(api.loadPreview({}, 2)).resolves.toBeNull()

    expect(api.preview.value?.count).toBe(3)
    scope.stop()
  })

  it('ignores a stale preview response', async () => {
    let resolveFirst: (value: unknown) => void = () => {}
    mocks.preview
      .mockReturnValueOnce(new Promise((resolve) => (resolveFirst = resolve)))
      .mockResolvedValueOnce({ data: { data: { count: 2, coefficient: 2 } } })
    const { api, scope } = setup()

    const first = api.loadPreview({}, 1)
    await api.loadPreview({}, 2)
    resolveFirst({ data: { data: { count: 1, coefficient: 1 } } })

    await expect(first).resolves.toBeNull()
    expect(api.preview.value?.coefficient).toBe(2)
    scope.stop()
  })

  it('starts the job, polls until it succeeds and then stops', async () => {
    mocks.getJob
      .mockResolvedValueOnce(job({ percent: 20 }))
      .mockResolvedValueOnce(job({ state: 'succeeded', percent: 100 }))
    const { api, scope } = setup()

    await expect(api.start({ product_group: 'G' }, 2)).resolves.toBe(true)
    await tick(0)
    expect(mocks.start).toHaveBeenCalledWith({ body: { product_group: 'G', coefficient: 2 } })
    expect(api.status.value?.percent).toBe(20)
    expect(api.running.value).toBe(true)

    await tick()
    expect(api.status.value?.state).toBe('succeeded')
    expect(api.running.value).toBe(false)
    await tick(10 * POLL_INTERVAL_MS)
    expect(mocks.getJob).toHaveBeenCalledTimes(2)
    scope.stop()
  })

  it('does not poll when the start is rejected', async () => {
    mocks.onResponse.mockReturnValue(undefined)
    const { api, scope } = setup()

    await expect(api.start({}, 2)).resolves.toBe(false)
    await tick(5 * POLL_INTERVAL_MS)

    expect(mocks.getJob).not.toHaveBeenCalled()
    expect(api.status.value).toBeNull()
    scope.stop()
  })

  it('gives up after repeated failed polls', async () => {
    mocks.getJob.mockResolvedValue({ error: 'boom' })
    mocks.onResponse.mockImplementation((response: { data?: unknown }) => response.data)
    const { api, scope } = setup()

    await api.start({}, 2)
    await tick(0)
    await tick(5 * POLL_INTERVAL_MS)

    expect(api.status.value?.state).toBe('failed')
    expect(mocks.getJob).toHaveBeenCalledTimes(3)
    scope.stop()
  })

  it('stops polling on reset', async () => {
    mocks.getJob.mockResolvedValue(job())
    const { api, scope } = setup()
    await api.start({}, 2)
    await tick(0)

    api.reset()
    await tick(5 * POLL_INTERVAL_MS)

    expect(mocks.getJob).toHaveBeenCalledTimes(1)
    expect(api.status.value).toBeNull()
    expect(api.preview.value).toBeNull()
    scope.stop()
  })
})
