import {
  warehouseApiRoutesProductGetProductsImportJob,
  warehouseApiRoutesProductStartProductsImport,
  type ProductSpreadsheetJobStatusSchema,
} from '@/client'
import { useApi } from '@/composables/use-api'
import { computed, onScopeDispose, ref } from 'vue'

export const POLL_INTERVAL_MS = 1000
const MAX_CONSECUTIVE_POLL_ERRORS = 3

const isActive = (status: ProductSpreadsheetJobStatusSchema | null) =>
  status?.state === 'pending' || status?.state === 'running'

/** Uploads a product spreadsheet and follows the import job by polling its state. */
export const useProductImportJob = () => {
  const { onResponse } = useApi()

  const status = ref<ProductSpreadsheetJobStatusSchema | null>(null)
  const starting = ref(false)
  const running = computed(() => starting.value || isActive(status.value))

  let timer: ReturnType<typeof setTimeout> | undefined
  let failedPolls = 0

  const poll = async (jobId: string) => {
    const response = await warehouseApiRoutesProductGetProductsImportJob({
      path: { job_id: jobId },
    })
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
      status.value = { job_id: jobId, state: 'failed', error: 'Stav importu se nepodařilo načíst' }
      return
    }
    if (!data || isActive(status.value)) {
      timer = setTimeout(() => poll(jobId), POLL_INTERVAL_MS)
    }
  }

  const reset = () => {
    clearTimeout(timer)
    status.value = null
  }

  /** Follows an already queued job (e.g. a catalog backup restore) */
  const follow = (jobId: string) => {
    reset()
    failedPolls = 0
    status.value = { job_id: jobId, state: 'pending' }
    void poll(jobId)
  }

  const start = async (file: File) => {
    reset()
    starting.value = true
    try {
      const data = onResponse(
        await warehouseApiRoutesProductStartProductsImport({ body: { file } }),
      )
      if (!data) {
        return false
      }
      follow(data.data.job_id)
      return true
    } finally {
      starting.value = false
    }
  }

  onScopeDispose(() => clearTimeout(timer))

  return { status, running, start, follow, reset }
}
