import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope, nextTick, ref } from 'vue'

import { POLL_INTERVAL_MS, useBackupJob, useBackupTracking } from '@/composables/use-backup-job'

const mocks = vi.hoisted(() => ({
  getJob: vi.fn(),
  onResponse: vi.fn(),
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesBackupJobsGetBackupJob: mocks.getJob,
}))

vi.mock('@/composables/use-api', () => ({
  useApi: () => ({ onResponse: mocks.onResponse }),
}))

const JOB_ID = '5c1e3c6e-9b7e-4c3a-8f57-1c2f7c9a0e11'

const job = (overrides: Record<string, unknown> = {}) => ({
  data: { data: { job_id: JOB_ID, state: 'running', percent: 10, ...overrides } },
})

const tick = (ms = POLL_INTERVAL_MS) => vi.advanceTimersByTimeAsync(ms)

describe('useBackupJob', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    Object.values(mocks).forEach((mock) => mock.mockReset())
    mocks.onResponse.mockImplementation((response: { data?: unknown }) => response.data)
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  const setup = () => {
    const scope = effectScope()
    return { scope, api: scope.run(() => useBackupJob())! }
  }

  it('polls the job until it succeeds and then stops', async () => {
    mocks.getJob
      .mockResolvedValueOnce(job({ percent: 20, stage: 'restore' }))
      .mockResolvedValueOnce(job({ state: 'succeeded', percent: 100 }))
    const { api, scope } = setup()

    api.follow(JOB_ID)
    expect(api.running.value).toBe(true)
    await tick(0)
    expect(mocks.getJob).toHaveBeenCalledWith({ path: { job_id: JOB_ID } })
    expect(api.status.value?.percent).toBe(20)

    await tick()
    expect(api.status.value?.state).toBe('succeeded')
    expect(api.running.value).toBe(false)
    await tick(10 * POLL_INTERVAL_MS)
    expect(mocks.getJob).toHaveBeenCalledTimes(2)
    scope.stop()
  })

  it('following the job that is already followed does not restart the polling', async () => {
    mocks.getJob.mockResolvedValue(job())
    const { api, scope } = setup()

    api.follow(JOB_ID)
    await tick(0)
    api.follow(JOB_ID)
    await tick(0)

    expect(mocks.getJob).toHaveBeenCalledTimes(1)
    scope.stop()
  })

  it('a failed job ends the polling', async () => {
    mocks.getJob.mockResolvedValueOnce(job({ state: 'failed', error: 'boom' }))
    const { api, scope } = setup()

    api.follow(JOB_ID)
    await tick(0)

    expect(api.status.value).toMatchObject({ state: 'failed', error: 'boom' })
    await tick(5 * POLL_INTERVAL_MS)
    expect(mocks.getJob).toHaveBeenCalledTimes(1)
    scope.stop()
  })

  it('gives up after repeated poll errors', async () => {
    mocks.getJob.mockResolvedValue({ error: 'down' })
    const { api, scope } = setup()

    api.follow(JOB_ID)
    await tick(0)
    await tick(6 * POLL_INTERVAL_MS)

    expect(api.status.value?.state).toBe('failed')
    expect(mocks.getJob).toHaveBeenCalledTimes(3)
    scope.stop()
  })

  it('backs off between the polls while the state cannot be loaded', async () => {
    mocks.getJob.mockResolvedValue({ error: 'down' })
    const { api, scope } = setup()

    api.follow(JOB_ID)
    await tick(0)
    expect(mocks.getJob).toHaveBeenCalledTimes(1)

    await tick(POLL_INTERVAL_MS) // a regular interval is not enough anymore
    expect(mocks.getJob).toHaveBeenCalledTimes(1)
    await tick(POLL_INTERVAL_MS)
    expect(mocks.getJob).toHaveBeenCalledTimes(2)

    await tick(3 * POLL_INTERVAL_MS)
    expect(mocks.getJob).toHaveBeenCalledTimes(2)
    await tick(POLL_INTERVAL_MS)
    expect(mocks.getJob).toHaveBeenCalledTimes(3)
    scope.stop()
  })

  it('reset stops the polling', async () => {
    mocks.getJob.mockResolvedValue(job())
    const { api, scope } = setup()

    api.follow(JOB_ID)
    await tick(0)
    api.reset()
    await tick(5 * POLL_INTERVAL_MS)

    expect(api.status.value).toBeNull()
    expect(mocks.getJob).toHaveBeenCalledTimes(1)
    scope.stop()
  })
})

describe('useBackupTracking', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    Object.values(mocks).forEach((mock) => mock.mockReset())
    mocks.onResponse.mockImplementation((response: { data?: unknown }) => response.data)
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('follows the running backup and refreshes the list once the task is done', async () => {
    mocks.getJob.mockResolvedValue(job({ state: 'succeeded', percent: 100 }))
    const refresh = vi.fn().mockResolvedValue(undefined)
    const rows = ref<{ status: string; job_id: string }[]>([])
    const scope = effectScope()
    const tracking = scope.run(() => useBackupTracking(rows, refresh))!

    rows.value = [{ status: 'running', job_id: JOB_ID }]
    await nextTick()
    await tick(0)

    expect(mocks.getJob).toHaveBeenCalledWith({ path: { job_id: JOB_ID } })
    expect(tracking.status.value?.state).toBe('succeeded')
    expect(refresh).toHaveBeenCalledTimes(1)
    scope.stop()
  })

  it('a running row without a task is only refreshed periodically', async () => {
    const refresh = vi.fn().mockResolvedValue(undefined)
    const rows = ref<{ status: string; job_id: string }[]>([])
    const scope = effectScope()
    scope.run(() => useBackupTracking(rows, refresh))

    rows.value = [{ status: 'running', job_id: '' }]
    await nextTick()
    await tick(2000)

    expect(mocks.getJob).not.toHaveBeenCalled()
    expect(refresh).toHaveBeenCalledTimes(1)
    scope.stop()
  })

  it.each(['succeeded', 'failed'])(
    'does not poll or refresh finished (%s) backups',
    async (status) => {
      const refresh = vi.fn().mockResolvedValue(undefined)
      const rows = ref<{ status: string; job_id: string }[]>([])
      const scope = effectScope()
      scope.run(() => useBackupTracking(rows, refresh))

      rows.value = [{ status, job_id: JOB_ID }]
      await nextTick()
      await tick(5000)

      expect(mocks.getJob).not.toHaveBeenCalled()
      expect(refresh).not.toHaveBeenCalled()
      scope.stop()
    },
  )
})
