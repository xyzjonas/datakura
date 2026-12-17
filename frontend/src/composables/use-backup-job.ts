import { warehouseApiRoutesBackupJobsGetBackupJob, type BackupJobStatusSchema } from '@/client'
import { useApi } from '@/composables/use-api'
import { computed, onScopeDispose, ref, watch, type Ref } from 'vue'

export const POLL_INTERVAL_MS = 1000
const MAX_POLL_INTERVAL_MS = 8000
const MAX_CONSECUTIVE_POLL_ERRORS = 3

const isActive = (status: BackupJobStatusSchema | null) =>
  status?.state === 'pending' || status?.state === 'running'

/**
 * Follows a queued backup task (create / restore, products / settings) by polling
 * its state and progress - the same mechanism for every kind of backup.
 */
export const useBackupJob = () => {
  const { onResponse } = useApi()

  const status = ref<BackupJobStatusSchema | null>(null)
  const running = computed(() => isActive(status.value))

  let timer: ReturnType<typeof setTimeout> | undefined
  let failedPolls = 0

  const poll = async (jobId: string) => {
    const response = await warehouseApiRoutesBackupJobsGetBackupJob({ path: { job_id: jobId } })
    const data = onResponse(response, {
      hideNotification: failedPolls + 1 < MAX_CONSECUTIVE_POLL_ERRORS,
    })
    if (status.value?.job_id !== jobId) {
      return // reset while the request was in flight
    }
    if (data) {
      failedPolls = 0
      status.value = data.data
    } else if (++failedPolls >= MAX_CONSECUTIVE_POLL_ERRORS) {
      status.value = { job_id: jobId, state: 'failed', error: 'Stav zálohy se nepodařilo načíst' }
      return
    }
    if (!data || isActive(status.value)) {
      // back off exponentially while the state cannot be loaded
      const delay = Math.min(POLL_INTERVAL_MS * 2 ** failedPolls, MAX_POLL_INTERVAL_MS)
      timer = setTimeout(() => poll(jobId), delay)
    }
  }

  const reset = () => {
    clearTimeout(timer)
    status.value = null
  }

  /** Starts polling a job, a job that is already followed is left alone */
  const follow = (jobId: string) => {
    if (status.value?.job_id === jobId && isActive(status.value)) {
      return
    }
    reset()
    failedPolls = 0
    status.value = { job_id: jobId, state: 'pending' }
    void poll(jobId)
  }

  onScopeDispose(() => clearTimeout(timer))

  return { status, running, follow, reset }
}

const LIST_REFRESH_MS = 2000

/**
 * A backup list that stays current: the running backup's task is followed (live progress)
 * and the list is reloaded while anything runs and once the task finishes.
 */
export const useBackupTracking = (
  rows: Ref<{ status: string; job_id: string }[]>,
  refresh: () => Promise<void>,
) => {
  const job = useBackupJob()

  let timer: ReturnType<typeof setTimeout> | undefined
  watch(rows, (current) => {
    clearTimeout(timer)
    const running = current.filter((row) => row.status === 'running')
    if (running.length) {
      // rows without a task (e.g. periodic runs) are only refreshed
      const traced = running.find((row) => row.job_id)
      if (traced) {
        job.follow(traced.job_id)
      }
      timer = setTimeout(refresh, LIST_REFRESH_MS)
    }
  })

  watch(
    () => job.status.value?.state,
    (state) => {
      if (state === 'succeeded' || state === 'failed') {
        void refresh()
      }
    },
  )

  onScopeDispose(() => clearTimeout(timer))

  return job
}
