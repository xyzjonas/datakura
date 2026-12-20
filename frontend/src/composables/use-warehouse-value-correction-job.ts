import {
  warehouseApiRoutesWarehouseValueCorrectionGetWarehouseValueCorrectionJob,
  warehouseApiRoutesWarehouseValueCorrectionPreviewWarehouseValueCorrection,
  warehouseApiRoutesWarehouseValueCorrectionStartWarehouseValueCorrection,
  type WarehouseValueCorrectionJobStatusSchema,
  type WarehouseValueCorrectionPreviewSchema,
} from '@/client'
import { useApi } from '@/composables/use-api'
import { computed, onScopeDispose, ref } from 'vue'

export const POLL_INTERVAL_MS = 1000
const MAX_CONSECUTIVE_POLL_ERRORS = 3

const isActive = (status: WarehouseValueCorrectionJobStatusSchema | null) =>
  status?.state === 'pending' || status?.state === 'running'

/** Previews and runs the warehouse value correction, following the job by polling. */
export const useWarehouseValueCorrectionJob = () => {
  const { onResponse } = useApi()

  const preview = ref<WarehouseValueCorrectionPreviewSchema | null>(null)
  const status = ref<WarehouseValueCorrectionJobStatusSchema | null>(null)
  const starting = ref(false)
  const running = computed(() => starting.value || isActive(status.value))

  let timer: ReturnType<typeof setTimeout> | undefined
  let failedPolls = 0
  let previewSeq = 0

  const loadPreview = async (target: number) => {
    const seq = ++previewSeq
    preview.value = null
    const data = onResponse(
      await warehouseApiRoutesWarehouseValueCorrectionPreviewWarehouseValueCorrection({
        body: { target_value: String(target) },
      }),
    )
    if (seq !== previewSeq) {
      return null
    }
    preview.value = data?.data ?? null
    return preview.value
  }

  const poll = async (jobId: string) => {
    const response = await warehouseApiRoutesWarehouseValueCorrectionGetWarehouseValueCorrectionJob(
      { path: { job_id: jobId } },
    )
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
      status.value = {
        job_id: jobId,
        state: 'failed',
        error: 'Stav korekce se nepodařilo načíst',
      }
      return
    }
    if (!data || isActive(status.value)) {
      timer = setTimeout(() => poll(jobId), POLL_INTERVAL_MS)
    }
  }

  const reset = () => {
    clearTimeout(timer)
    previewSeq++
    status.value = null
    preview.value = null
  }

  const start = async (target: number) => {
    clearTimeout(timer)
    status.value = null
    failedPolls = 0
    starting.value = true
    try {
      const data = onResponse(
        await warehouseApiRoutesWarehouseValueCorrectionStartWarehouseValueCorrection({
          body: { target_value: String(target) },
        }),
      )
      if (!data) {
        return false
      }
      status.value = { job_id: data.data.job_id, state: 'pending' }
      void poll(data.data.job_id)
      return true
    } finally {
      starting.value = false
    }
  }

  onScopeDispose(() => clearTimeout(timer))

  return { preview, status, running, loadPreview, start, reset }
}
