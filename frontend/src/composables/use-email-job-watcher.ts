import { warehouseApiRoutesEmailGetEmailJob } from '@/client'
import { useApi } from '@/composables/use-api'
import { useQuasar } from 'quasar'

export const POLL_INTERVAL_MS = 1000
export const MAX_POLLS = 120

/**
 * Follows a queued e-mail job in the background (it is not bound to any dialog or component) and
 * tells the user how the delivery ended. Resolves with `true` once the mail was sent.
 */
export const useEmailJobWatcher = () => {
  const { onResponse } = useApi()
  const $q = useQuasar()

  const watchEmailJob = async (jobId: string): Promise<boolean> => {
    for (let i = 0; i < MAX_POLLS; i++) {
      const status = onResponse(
        await warehouseApiRoutesEmailGetEmailJob({ path: { job_id: jobId } }),
        { hideNotification: true },
      )
      const state = status?.data.state
      if (state === 'succeeded') {
        $q.notify({ type: 'positive', message: 'E-mail byl odeslán' })
        return true
      }
      if (state === 'failed') {
        $q.notify({
          type: 'negative',
          message: 'E-mail se nepodařilo odeslat',
          caption: status?.data.error ?? undefined,
        })
        return false
      }
      await new Promise((resolve) => setTimeout(resolve, POLL_INTERVAL_MS))
    }
    $q.notify({
      type: 'warning',
      message: 'Stav odeslání e-mailu se nepodařilo zjistit',
      caption: 'Běží worker a fronta?',
    })
    return false
  }

  return { watchEmailJob }
}
