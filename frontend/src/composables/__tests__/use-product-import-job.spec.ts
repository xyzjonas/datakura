import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope } from 'vue'

import { POLL_INTERVAL_MS, useProductImportJob } from '@/composables/use-product-import-job'

const mocks = vi.hoisted(() => ({
  start: vi.fn(),
  getJob: vi.fn(),
  onResponse: vi.fn(),
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesProductStartProductsImport: mocks.start,
  warehouseApiRoutesProductGetProductsImportJob: mocks.getJob,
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
  return { scope, api: scope.run(() => useProductImportJob())! }
}

describe('useProductImportJob', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    Object.values(mocks).forEach((mock) => mock.mockReset())
    mocks.onResponse.mockImplementation((response: { data?: unknown }) => response.data)
    mocks.start.mockResolvedValue({ data: { data: { job_id: JOB_ID } } })
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('uploads the file, polls until the job succeeds and then stops', async () => {
    mocks.getJob
      .mockResolvedValueOnce(job({ percent: 20 }))
      .mockResolvedValueOnce(job({ state: 'succeeded', percent: 100 }))
    const { api, scope } = setup()
    const file = new File([], 'p.xlsx')

    await expect(api.start(file)).resolves.toBe(true)
    await tick(0)
    expect(mocks.start).toHaveBeenCalledWith({ body: { file } })
    expect(api.status.value?.percent).toBe(20)
    expect(api.running.value).toBe(true)

    await tick()
    expect(api.status.value?.state).toBe('succeeded')
    expect(api.running.value).toBe(false)
    await tick(10 * POLL_INTERVAL_MS)
    expect(mocks.getJob).toHaveBeenCalledTimes(2)
    scope.stop()
  })

  it('follows an already queued job without uploading anything', async () => {
    mocks.getJob.mockResolvedValueOnce(job({ state: 'succeeded', percent: 100 }))
    const { api, scope } = setup()

    api.follow(JOB_ID)
    expect(api.status.value).toEqual({ job_id: JOB_ID, state: 'pending' })
    expect(api.running.value).toBe(true)
    await tick(0)

    expect(mocks.start).not.toHaveBeenCalled()
    expect(mocks.getJob).toHaveBeenCalledWith({ path: { job_id: JOB_ID } })
    expect(api.status.value?.state).toBe('succeeded')
    scope.stop()
  })

  it('does not poll when the upload is rejected', async () => {
    mocks.onResponse.mockReturnValue(undefined)
    const { api, scope } = setup()

    await expect(api.start(new File([], 'bad.xlsx'))).resolves.toBe(false)
    await tick(5 * POLL_INTERVAL_MS)

    expect(mocks.getJob).not.toHaveBeenCalled()
    expect(api.status.value).toBeNull()
    scope.stop()
  })

  it('gives up after repeated polling errors', async () => {
    mocks.getJob.mockResolvedValue({ error: 'x' })
    const { api, scope } = setup()
    await api.start(new File([], 'p.xlsx'))
    mocks.onResponse.mockImplementation(() => undefined)

    await tick(0)
    await tick()
    await tick()

    expect(api.status.value?.state).toBe('failed')
    expect(mocks.getJob).toHaveBeenCalledTimes(3)
    scope.stop()
  })

  it('stops polling after reset', async () => {
    mocks.getJob.mockResolvedValue(job())
    const { api, scope } = setup()
    await api.start(new File([], 'p.xlsx'))
    await tick(0)

    api.reset()
    await tick(5 * POLL_INTERVAL_MS)

    expect(api.status.value).toBeNull()
    expect(mocks.getJob).toHaveBeenCalledTimes(1)
    scope.stop()
  })
})
