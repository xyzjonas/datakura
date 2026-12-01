import type { MonthlyMetricSchema } from '@/client'
import { onMounted, ref } from 'vue'

type MonthlyMetricResult = Promise<{
  data?: { data: MonthlyMetricSchema }
  response: { ok: boolean; statusText: string }
}>

/** Loads a monthly metric (month-to-date + previous month + 12 month trend) once on mount. */
export const useMonthlyMetric = (fetcher: () => MonthlyMetricResult) => {
  const loading = ref(true)
  const errorMessage = ref<string | null>(null)
  const metric = ref<MonthlyMetricSchema | null>(null)

  const load = async () => {
    loading.value = true
    errorMessage.value = null

    try {
      const result = await fetcher()

      if (!result.response.ok || !result.data) {
        errorMessage.value = result.response.statusText || 'Zkuste obnovit stránku.'
        metric.value = null
        return
      }

      metric.value = result.data.data
    } catch (error) {
      errorMessage.value = error instanceof Error ? error.message : 'Zkuste obnovit stránku.'
      metric.value = null
    } finally {
      loading.value = false
    }
  }

  onMounted(load)

  return { loading, errorMessage, metric }
}
