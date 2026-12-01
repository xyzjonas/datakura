import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'

import DashboardLayoutSetting from '../DashboardLayoutSetting.vue'
import { useDashboardLayout } from '@/composables/use-dashboard-layout'

installQuasarPlugin()

vi.mock('@/components/widgets/dashboard-widgets', () => {
  const widgets = [
    { key: 'a', label: 'Widget A', description: 'aa', icon: 'home', component: {} },
    { key: 'b', label: 'Widget B', description: 'bb', icon: 'home', component: {} },
  ]
  return { DASHBOARD_WIDGETS: widgets, DASHBOARD_WIDGET_KEYS: widgets.map((w) => w.key) }
})

describe('DashboardLayoutSetting', () => {
  beforeEach(() => {
    useDashboardLayout().reset()
  })

  it('previews every selected widget as a tile', () => {
    const wrapper = mount(DashboardLayoutSetting)

    const tiles = wrapper.findAll('[data-testid="dashboard-preview-tile"]')
    expect(tiles).toHaveLength(2)
    expect(tiles[0]!.text()).toContain('Widget A')
    expect(tiles[1]!.text()).toContain('Widget B')
  })

  it('the preview follows the column count', async () => {
    const wrapper = mount(DashboardLayoutSetting)

    useDashboardLayout().columns.value = 2
    await nextTick()

    expect(
      (
        wrapper.get('[data-testid="dashboard-preview"]').element as HTMLElement
      ).style.getPropertyValue('--widget-cols'),
    ).toBe('2')
  })

  it('removes a widget from the preview when it is unselected', async () => {
    const wrapper = mount(DashboardLayoutSetting)

    useDashboardLayout().widgetKeys.value = ['b']
    await nextTick()

    const tiles = wrapper.findAll('[data-testid="dashboard-preview-tile"]')
    expect(tiles).toHaveLength(1)
    expect(tiles[0]!.text()).toContain('Widget B')
  })

  it('explains that the section is hidden when nothing is selected', async () => {
    const wrapper = mount(DashboardLayoutSetting)

    useDashboardLayout().widgetKeys.value = []
    await nextTick()

    expect(wrapper.find('[data-testid="dashboard-preview"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('Žádný ukazatel není vybrán')
  })
})
