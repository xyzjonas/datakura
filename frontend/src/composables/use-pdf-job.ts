import {
  warehouseApiRoutesPdfJobsGetPdfJob,
  warehouseApiRoutesPdfJobsStartPdfJob,
  type PdfJobStartSchema,
} from '@/client'
import { useApi } from '@/composables/use-api'
import { resolveUrl } from '@/utils/api-base-url'
import { useQuasar } from 'quasar'
import { ref } from 'vue'

export const PDF_POLL_INTERVAL_MS = 500
/** a bit above the worker's hard time limit - the job then reports `failed` itself */
export const PDF_TIMEOUT_MS = 160_000

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

/**
 * PDFs are rendered by a worker: starts the job, polls it and hands out the (media) link.
 * Failures and timeouts are reported with a notification.
 */
export const usePdfJob = () => {
  const { onResponse } = useApi()
  const $q = useQuasar()
  const rendering = ref(false)

  const fail = (message: string) => {
    $q.notify({ type: 'negative', message })
    return null
  }

  /** Renders the document, resolves with the URL of the PDF (`null` = failed, user notified) */
  const renderPdf = async (params: PdfJobStartSchema): Promise<string | null> => {
    rendering.value = true
    try {
      const started = onResponse(await warehouseApiRoutesPdfJobsStartPdfJob({ body: params }))
      if (!started) return null
      const jobId = started.data.job_id

      const deadline = Date.now() + PDF_TIMEOUT_MS
      while (Date.now() < deadline) {
        await sleep(PDF_POLL_INTERVAL_MS)
        const status = onResponse(
          await warehouseApiRoutesPdfJobsGetPdfJob({ path: { job_id: jobId } }),
        )
        if (!status) return null
        if (status.data.state === 'succeeded' && status.data.url) {
          return resolveUrl(status.data.url)
        }
        if (status.data.state === 'failed') {
          return fail(status.data.error ?? 'Vytvoření PDF se nezdařilo.')
        }
      }
      return fail('Vytvoření PDF trvá příliš dlouho.')
    } finally {
      rendering.value = false
    }
  }

  /**
   * Renders the document and opens the PDF in a new tab. The tab is opened right away
   * (a popup opened after a long wait would be blocked) and pointed at the file later.
   */
  const openPdf = async (params: PdfJobStartSchema): Promise<boolean> => {
    const tab = window.open('', '_blank')
    const url = await renderPdf(params)
    if (!url) {
      tab?.close()
      return false
    }
    if (tab) tab.location.href = url
    else window.open(url, '_blank')
    return true
  }

  return { renderPdf, openPdf, rendering }
}
