import {
  DEFAULT_DASHBOARD_LAYOUT,
  getDashboardWidget,
  type DashboardLayoutItem,
} from '@/components/widgets/dashboard-widgets'
import { getDashboardLayout, resetDashboardLayout, saveDashboardLayout } from '@/client/sdk.gen'
import { ref } from 'vue'

const clone = (items: DashboardLayoutItem[]): DashboardLayoutItem[] =>
  items.map((item) => ({ ...item }))

/** Stored layouts may contain widgets this version does not know (yet / any more) - skip them. */
export const withKnownWidgets = (items: DashboardLayoutItem[]) =>
  items.filter((item) => getDashboardWidget(item.key))

/** Home page grid layout of the current user (stored on the backend, default if none stored). */
export const useDashboardLayout = () => {
  const layout = ref<DashboardLayoutItem[]>(clone(DEFAULT_DASHBOARD_LAYOUT))
  const loading = ref(false)

  const load = async () => {
    loading.value = true
    try {
      const response = await getDashboardLayout()
      const stored = response.data?.data.items
      layout.value = stored ? withKnownWidgets(stored) : clone(DEFAULT_DASHBOARD_LAYOUT)
    } finally {
      loading.value = false
    }
  }

  /** @returns true when saved */
  const save = async (items: DashboardLayoutItem[]) => {
    const response = await saveDashboardLayout({ body: { items: withKnownWidgets(items) } })
    if (!response.data) {
      return false
    }
    layout.value = withKnownWidgets(response.data.data.items ?? [])
    return true
  }

  /** @returns true when reset */
  const reset = async () => {
    const response = await resetDashboardLayout()
    if (!response.data) {
      return false
    }
    layout.value = clone(DEFAULT_DASHBOARD_LAYOUT)
    return true
  }

  return { layout, loading, load, save, reset }
}
