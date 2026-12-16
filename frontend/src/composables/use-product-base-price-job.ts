import {
  warehouseApiRoutesProductGetBasePriceRecalculationJob,
  warehouseApiRoutesProductPreviewBasePriceRecalculation,
  warehouseApiRoutesProductStartBasePriceRecalculation,
  type ProductBasePriceJobStatusSchema,
  type ProductBasePricePreviewSchema,
  type ProductBasePriceRecalculationSchema,
} from '@/client'
import { useApi } from '@/composables/use-api'
import { computed, onScopeDispose, ref } from 'vue'

export const POLL_INTERVAL_MS = 1000
const MAX_CONSECUTIVE_POLL_ERRORS = 3

export type ProductBasePriceFilters = Omit<ProductBasePriceRecalculationSchema, 'coefficient'>

const isActive = (status: ProductBasePriceJobStatusSchema | null) =>
  status?.state === 'pending' || status?.state === 'running'

/** Previews and runs the bulk base price recalculation, following the job by polling. */
export const useProductBasePriceJob = () => {
  const { onResponse } = useApi()

  const preview = ref<ProductBasePricePreviewSchema | null>(null)
  const status = ref<ProductBasePriceJobStatusSchema | null>(null)
  const starting = ref(false)
  const running = computed(() => starting.value || isActive(status.value))

  let timer: ReturnType<typeof setTimeout> | undefined
  let failedPolls = 0
  let previewSeq = 0

  const loadPreview = async (filters: ProductBasePriceFilters, coefficient?: number | null) => {
    const seq = ++previewSeq
    const response = await warehouseApiRoutesProductPreviewBasePriceRecalculation({
      body: { ...filters, coefficient: coefficient ?? null },
    })
    const data = onResponse(response)
    if (seq === previewSeq) {
      // keep the last good preview when the request failed
      preview.value = data?.data ?? preview.value
    }
    return seq === previewSeq ? (data?.data ?? null) : null
  }

  const poll = async (jobId: string) => {
    const response = await warehouseApiRoutesProductGetBasePriceRecalculationJob({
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
      status.value = {
        job_id: jobId,
        state: 'failed',
        error: 'Stav přepočtu se nepodařilo načíst',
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

  const start = async (filters: ProductBasePriceFilters, coefficient: number) => {
    clearTimeout(timer)
    status.value = null
    failedPolls = 0
    starting.value = true
    try {
      const data = onResponse(
        await warehouseApiRoutesProductStartBasePriceRecalculation({
          body: { ...filters, coefficient },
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
