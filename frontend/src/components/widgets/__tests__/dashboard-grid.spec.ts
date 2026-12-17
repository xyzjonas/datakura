import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, nextTick, ref } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import DashboardGrid from '../DashboardGrid.vue'

installQuasarPlugin()

const gs = vi.hoisted(() => ({
  instance: null as null | {
    handlers: Record<string, () => void>
    nodes: Array<{ id: string; x: number; y: number; w: number; h: number }>
    column: number
    setStatic: ReturnType<typeof vi.fn>
    destroy: ReturnType<typeof vi.fn>
  },
  init: null as unknown as ReturnType<typeof vi.fn>,
}))

vi.mock('gridstack', () => {
  gs.init = vi.fn((_opts: unknown, el: HTMLElement) => {
    gs.instance = {
      handlers: {},
      // like gridstack: pick the items up from the rendered gs-* attributes
      nodes: Array.from(el.querySelectorAll('.grid-stack-item')).map((item) => ({
        id: item.getAttribute('gs-id')!,
        x: Number(item.getAttribute('gs-x')),
        y: Number(item.getAttribute('gs-y')),
        w: Number(item.getAttribute('gs-w')),
        h: Number(item.getAttribute('gs-h')),
      })),
      column: 12,
      setStatic: vi.fn(),
      destroy: vi.fn(),
    }
    const inst = gs.instance
    return {
      on: (name: string, cb: () => void) => (inst.handlers[name] = cb),
      getColumn: () => inst.column,
      getGridItems: () => inst.nodes.map((node) => ({ gridstackNode: node })),
      setStatic: inst.setStatic,
      destroy: inst.destroy,
    }
  })
  return { GridStack: { init: gs.init } }
})
vi.mock('gridstack/dist/gridstack.min.css', () => ({}))

vi.mock('../dashboard-widgets', () => {
  const widgets = ['a', 'b'].map((key) => ({
    key,
    label: key,
    component: { template: `<div data-testid="live-${key}" />` },
  }))
  return {
    DASHBOARD_COLUMNS: 12,
    getDashboardWidget: (key: string) => widgets.find((w) => w.key === key),
  }
})

const layout = [
  { key: 'a', x: 0, y: 0, w: 4, h: 2 },
  { key: 'b', x: 4, y: 0, w: 4, h: 2 },
]

const mountGrid = (props: { layout?: typeof layout; editing?: boolean } = {}) =>
  mount(
    defineComponent({
      components: { DashboardGrid },
      props: { editing: Boolean },
      setup: () => ({ layout: ref(props.layout ?? layout) }),
      template: '<DashboardGrid v-model:layout="layout" :editing="editing" />',
    }),
    {
      props: { editing: props.editing ?? false },
      global: { stubs: { WidgetPreview: { template: '<div data-testid="preview" />' } } },
    },
  )

describe('DashboardGrid', () => {
  beforeEach(() => {
    gs.instance = null
    gs.init.mockClear()
  })

  it('renders live widgets when not editing', () => {
    const wrapper = mountGrid()

    expect(wrapper.find('[data-testid="live-a"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="live-b"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="preview"]').exists()).toBe(false)
    expect(gs.init.mock.calls[0]![0]).toMatchObject({ staticGrid: true, column: 12 })
  })

  it('renders static previews with remove buttons when editing', () => {
    const wrapper = mountGrid({ editing: true })

    expect(wrapper.findAll('[data-testid="preview"]')).toHaveLength(2)
    expect(wrapper.find('[data-testid="live-a"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="remove-a"]').exists()).toBe(true)
    expect(gs.init.mock.calls[0]![0]).toMatchObject({ staticGrid: false })
  })

  it('ignores widgets with an unknown key', () => {
    const wrapper = mountGrid({ layout: [...layout, { key: 'gone', x: 0, y: 2, w: 1, h: 1 }] })

    expect(wrapper.find('[data-testid="grid-item-gone"]').exists()).toBe(false)
    expect(wrapper.findAll('.grid-stack-item')).toHaveLength(2)
  })

  it('toggles the grid static mode with editing', async () => {
    const wrapper = mountGrid()

    await wrapper.setProps({ editing: true })

    expect(gs.instance!.setStatic).toHaveBeenCalledWith(false)
  })

  it('writes dragged / resized positions back to the model', async () => {
    const wrapper = mountGrid({ editing: true })
    gs.instance!.nodes = [
      { id: 'a', x: 0, y: 0, w: 6, h: 3 },
      { id: 'b', x: 6, y: 0, w: 6, h: 3 },
    ]

    gs.instance!.handlers.change!()
    await flushPromises()

    expect(wrapper.vm.layout).toEqual([
      { key: 'a', x: 0, y: 0, w: 6, h: 3 },
      { key: 'b', x: 6, y: 0, w: 6, h: 3 },
    ])
    // own changes do not rebuild the grid
    expect(gs.init).toHaveBeenCalledTimes(1)
  })

  it('does not store positions of the 1-column mobile mode', async () => {
    const wrapper = mountGrid({ editing: true })
    gs.instance!.column = 1
    gs.instance!.nodes = [{ id: 'a', x: 0, y: 0, w: 1, h: 2 }]

    gs.instance!.handlers.change!()
    await flushPromises()

    expect(wrapper.vm.layout).toEqual(layout)
  })

  it('removes a widget and rebuilds the grid', async () => {
    const wrapper = mountGrid({ editing: true })
    const first = gs.instance!

    await wrapper.find('[data-testid="remove-a"]').trigger('click')
    await flushPromises()

    expect(wrapper.vm.layout).toEqual([layout[1]])
    expect(first.destroy).toHaveBeenCalled()
    expect(gs.init).toHaveBeenCalledTimes(2)
    expect(wrapper.find('[data-testid="grid-item-a"]').exists()).toBe(false)
  })

  it('rebuilds the grid when the layout is replaced from outside', async () => {
    const wrapper = mountGrid({ editing: true })

    wrapper.vm.layout = [layout[0]!]
    await nextTick()
    await flushPromises()

    expect(gs.init).toHaveBeenCalledTimes(2)
  })

  it('destroys the grid on unmount without removing the DOM', () => {
    const wrapper = mountGrid()
    const inst = gs.instance!

    wrapper.unmount()

    expect(inst.destroy).toHaveBeenCalledWith(false)
  })
})
