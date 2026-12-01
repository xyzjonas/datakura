import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'

import HomeView from '../HomeView.vue'
import { useDashboardLayout } from '@/composables/use-dashboard-layout'

installQuasarPlugin()

vi.mock('@/components/widgets/dashboard-widgets', () => {
  const widgets = ['a', 'b', 'c'].map((key) => ({
    key,
    label: key,
    component: { template: `<div data-testid="kpi-${key}" />` },
  }))
  return { DASHBOARD_WIDGETS: widgets, DASHBOARD_WIDGET_KEYS: widgets.map((w) => w.key) }
})

const mountView = () =>
  mount(HomeView, {
    global: {
      stubs: {
        ForegroundPanel: { template: '<div><slot /></div>' },
        RecentActivityWidget: true,
        RecentStockMovementsWidget: true,
        MovementDialog: true,
        WidgetGrid: {
          name: 'WidgetGrid',
          props: ['columns'],
          template: '<div data-testid="grid"><slot /></div>',
        },
      },
    },
  })

describe('HomeView key indicators', () => {
  beforeEach(() => {
    useDashboardLayout().reset()
  })

  it('renders the selected widgets inside the grid', () => {
    useDashboardLayout().widgetKeys.value = ['a', 'c']

    const wrapper = mountView()

    expect(wrapper.find('[data-testid="kpi-a"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="kpi-b"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="kpi-c"]').exists()).toBe(true)
  })

  it('passes the configured column count to the grid', async () => {
    const wrapper = mountView()

    useDashboardLayout().columns.value = 2
    await nextTick()

    expect(wrapper.findComponent({ name: 'WidgetGrid' }).props('columns')).toBe(2)
  })

  it('hides the whole section when no widget is selected', () => {
    useDashboardLayout().widgetKeys.value = []

    const wrapper = mountView()

    expect(wrapper.find('[data-testid="grid"]').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('Klíčové ukazatele skladu')
  })
})
