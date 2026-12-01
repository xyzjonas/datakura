import { DASHBOARD_WIDGETS, DASHBOARD_WIDGET_KEYS } from '@/components/widgets/dashboard-widgets'
import { useLocalStorage } from '@vueuse/core'
import { computed } from 'vue'

export const DASHBOARD_MIN_COLUMNS = 1
export const DASHBOARD_MAX_COLUMNS = 4
export const DASHBOARD_DEFAULT_COLUMNS = 3

interface StoredDashboardLayout {
  widgets: string[]
  columns: number
}

const stored = useLocalStorage<StoredDashboardLayout>('app-setting-dashboard-layout', {
  widgets: [...DASHBOARD_WIDGET_KEYS],
  columns: DASHBOARD_DEFAULT_COLUMNS,
})

const clampColumns = (value: unknown) => {
  const parsed = Math.round(Number(value))
  if (!Number.isFinite(parsed)) {
    return DASHBOARD_DEFAULT_COLUMNS
  }
  return Math.min(DASHBOARD_MAX_COLUMNS, Math.max(DASHBOARD_MIN_COLUMNS, parsed))
}

/**
 * Which widgets the "Klíčové ukazatele" dashboard section shows and in how many columns.
 * Stored per browser; stale / unknown stored values are ignored, widgets keep catalogue order.
 */
export const useDashboardLayout = () => {
  const widgetKeys = computed<string[]>({
    get() {
      const selected = new Set(Array.isArray(stored.value.widgets) ? stored.value.widgets : [])
      return DASHBOARD_WIDGET_KEYS.filter((key) => selected.has(key))
    },
    set(value) {
      stored.value = { ...stored.value, widgets: value }
    },
  })

  const columns = computed<number>({
    get: () => clampColumns(stored.value.columns),
    set: (value) => {
      stored.value = { ...stored.value, columns: clampColumns(value) }
    },
  })

  const widgets = computed(() =>
    DASHBOARD_WIDGETS.filter((widget) => widgetKeys.value.includes(widget.key)),
  )

  const reset = () => {
    stored.value = { widgets: [...DASHBOARD_WIDGET_KEYS], columns: DASHBOARD_DEFAULT_COLUMNS }
  }

  return { widgetKeys, widgets, columns, reset }
}
