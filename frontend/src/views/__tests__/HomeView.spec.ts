import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import HomeView from '../HomeView.vue'

installQuasarPlugin()

const state = vi.hoisted(() => ({ scannerMode: null as unknown as { value: boolean } }))
vi.mock('@/composables/use-app-settings', async () => {
  const { ref } = await import('vue')
  state.scannerMode = ref(false)
  return { useAppSettings: () => ({ scannerMode: state.scannerMode }) }
})

const sdk = vi.hoisted(() => ({
  getDashboardLayout: vi.fn(),
  saveDashboardLayout: vi.fn(),
  resetDashboardLayout: vi.fn(),
}))
vi.mock('@/client/sdk.gen', () => sdk)

vi.mock('@/components/widgets/dashboard-widgets', async () => {
  const widgets = ['a', 'b'].map((key) => ({
    key,
    label: key,
    description: '',
    icon: 'x',
    unique: true,
    defaultSize: { w: 4, h: 2 },
    component: { template: `<div data-testid="live-${key}" />` },
  }))
  return {
    DASHBOARD_COLUMNS: 12,
    DASHBOARD_WIDGETS: widgets,
    DEFAULT_DASHBOARD_LAYOUT: [
      { key: 'a', x: 0, y: 0, w: 4, h: 2 },
      { key: 'b', x: 4, y: 0, w: 4, h: 2 },
    ],
    getDashboardWidget: (key: string) => widgets.find((w) => w.key === key),
  }
})

const DashboardGridStub = {
  name: 'DashboardGrid',
  props: ['layout', 'editing'],
  emits: ['update:layout', 'update:editing'],
  template:
    '<div data-testid="grid" :data-editing="editing">{{ layout.map((i) => i.key).join(",") }}</div>',
}
const PickerStub = {
  name: 'WidgetPickerDialog',
  props: ['modelValue', 'placed'],
  emits: ['select', 'update:modelValue'],
  template: '<div />',
}

const mountView = async () => {
  const wrapper = mount(HomeView, {
    global: {
      stubs: { MobileHome: true, DashboardGrid: DashboardGridStub, WidgetPickerDialog: PickerStub },
    },
  })
  await flushPromises()
  return wrapper
}

const stored = [{ key: 'b', x: 0, y: 0, w: 6, h: 2 }]
const grid = (wrapper: Awaited<ReturnType<typeof mountView>>) =>
  wrapper.findComponent({ name: 'DashboardGrid' })
const click = async (wrapper: Awaited<ReturnType<typeof mountView>>, testId: string) => {
  await wrapper.find(`[data-testid="${testId}"]`).trigger('click')
  await flushPromises()
}

describe('HomeView dashboard', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    state.scannerMode.value = false
    sdk.getDashboardLayout.mockResolvedValue({ data: { data: { items: null } } })
    sdk.saveDashboardLayout.mockImplementation(async ({ body }) => ({
      data: { data: { items: body.items } },
    }))
    sdk.resetDashboardLayout.mockResolvedValue({ data: { data: { items: null } } })
  })

  it('shows the default layout read-only when nothing is stored', async () => {
    const wrapper = await mountView()

    expect(
      grid(wrapper)
        .props('layout')
        .map((i: { key: string }) => i.key),
    ).toEqual(['a', 'b'])
    expect(grid(wrapper).props('editing')).toBe(false)
    expect(wrapper.find('[data-testid="edit-layout"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="save-layout"]').exists()).toBe(false)
  })

  it('shows the stored layout', async () => {
    sdk.getDashboardLayout.mockResolvedValue({ data: { data: { items: stored } } })

    const wrapper = await mountView()

    expect(grid(wrapper).props('layout')).toEqual(stored)
  })

  it('shows the empty state for an empty stored layout', async () => {
    sdk.getDashboardLayout.mockResolvedValue({ data: { data: { items: [] } } })

    const wrapper = await mountView()

    expect(wrapper.find('[data-testid="empty-dashboard"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="edit-layout"]').exists()).toBe(true)
  })

  it('keeps the toolbar visible at every screen size', async () => {
    const wrapper = await mountView()

    const classes = wrapper.find('[data-testid="dashboard-toolbar"]').classes()

    expect(classes).not.toContain('hidden')
    expect(classes.some((c) => c.endsWith(':flex'))).toBe(false)
  })

  it('toggles edit mode with the toolbar', async () => {
    const wrapper = await mountView()

    await click(wrapper, 'edit-layout')

    expect(grid(wrapper).props('editing')).toBe(true)
    for (const id of ['add-widget', 'save-layout', 'cancel-edit', 'reset-layout']) {
      expect(wrapper.find(`[data-testid="${id}"]`).exists()).toBe(true)
    }
    expect(wrapper.find('[data-testid="edit-layout"]').exists()).toBe(false)
  })

  it('adds a widget picked in the dialog below the existing ones', async () => {
    sdk.getDashboardLayout.mockResolvedValue({ data: { data: { items: stored } } })
    const wrapper = await mountView()
    await click(wrapper, 'edit-layout')

    wrapper.findComponent({ name: 'WidgetPickerDialog' }).vm.$emit('select', 'a')
    await flushPromises()

    expect(grid(wrapper).props('layout')).toEqual([...stored, { key: 'a', x: 0, y: 2, w: 4, h: 2 }])
  })

  it('passes the placed widget keys to the picker', async () => {
    sdk.getDashboardLayout.mockResolvedValue({ data: { data: { items: stored } } })
    const wrapper = await mountView()

    expect(wrapper.findComponent({ name: 'WidgetPickerDialog' }).props('placed')).toEqual(['b'])
  })

  it('saves the draft and leaves edit mode', async () => {
    const wrapper = await mountView()
    await click(wrapper, 'edit-layout')
    grid(wrapper).vm.$emit('update:layout', [{ key: 'a', x: 2, y: 3, w: 5, h: 1 }])
    await flushPromises()

    await click(wrapper, 'save-layout')

    expect(sdk.saveDashboardLayout).toHaveBeenCalledWith({
      body: { items: [{ key: 'a', x: 2, y: 3, w: 5, h: 1 }] },
    })
    expect(grid(wrapper).props('editing')).toBe(false)
    expect(grid(wrapper).props('layout')).toEqual([{ key: 'a', x: 2, y: 3, w: 5, h: 1 }])
  })

  it('stays in edit mode when saving fails', async () => {
    sdk.saveDashboardLayout.mockResolvedValue({ error: {} })
    const wrapper = await mountView()
    await click(wrapper, 'edit-layout')

    await click(wrapper, 'save-layout')

    expect(grid(wrapper).props('editing')).toBe(true)
  })

  it('cancel discards the draft', async () => {
    const wrapper = await mountView()
    await click(wrapper, 'edit-layout')
    grid(wrapper).vm.$emit('update:layout', [])
    await flushPromises()

    await click(wrapper, 'cancel-edit')

    expect(sdk.saveDashboardLayout).not.toHaveBeenCalled()
    expect(grid(wrapper).props('editing')).toBe(false)
    expect(grid(wrapper).props('layout')).toHaveLength(2)
  })

  it('reset restores the default layout', async () => {
    sdk.getDashboardLayout.mockResolvedValue({ data: { data: { items: stored } } })
    const wrapper = await mountView()
    await click(wrapper, 'edit-layout')

    await click(wrapper, 'reset-layout')

    expect(sdk.resetDashboardLayout).toHaveBeenCalled()
    expect(grid(wrapper).props('layout')).toHaveLength(2)
    expect(grid(wrapper).props('editing')).toBe(false)
  })

  it('shows the mobile home and loads nothing in scanner mode', async () => {
    state.scannerMode.value = true

    const wrapper = await mountView()

    expect(wrapper.findComponent({ name: 'MobileHome' }).exists()).toBe(true)
    expect(sdk.getDashboardLayout).not.toHaveBeenCalled()
  })
})
