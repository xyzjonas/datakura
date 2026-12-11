import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import ManufacturingOrderCta from '../ManufacturingOrderCta.vue'
import ManufacturingOrderMenu from '../ManufacturingOrderMenu.vue'

installQuasarPlugin()

const passthrough = { template: '<div><slot /><slot name="danger" /></div>' }
const stubs = {
  DocumentActionsMenu: passthrough,
  DocumentMenuItem: {
    emits: ['click'],
    props: ['label', 'danger'],
    template: '<button :data-danger="danger" @click="$emit(\'click\')">{{ label }}</button>',
  },
}

describe('ManufacturingOrderMenu', () => {
  it('holds cancel as the only (danger) item and emits it', async () => {
    const w = mount(ManufacturingOrderMenu, { props: { cancellable: true }, global: { stubs } })
    const items = w.findAll('button')
    expect(items.map((b) => b.text())).toEqual(['Zrušit'])
    expect(items[0]!.attributes('data-danger')).toBeDefined()
    await items[0]!.trigger('click')
    expect(w.emitted('cancel')).toHaveLength(1)
  })

  it('is hidden for finished orders', () => {
    const w = mount(ManufacturingOrderMenu, { props: { cancellable: false }, global: { stubs } })
    expect(w.find('button').exists()).toBe(false)
  })
})

describe('ManufacturingOrderCta', () => {
  it.each([
    ['draft', 'confirm-order', 'confirm'],
    ['in_progress', 'complete-order', 'complete'],
  ] as const)('%s shows %s and emits %s', async (state, test, event) => {
    const w = mount(ManufacturingOrderCta, { props: { state, hasItems: true } })
    await w.find(`[data-test="${test}"]`).trigger('click')
    expect(w.emitted(event)).toHaveLength(1)
  })

  it.each(['confirmed', 'completed', 'cancelled'])('renders nothing for %s', (state) => {
    const w = mount(ManufacturingOrderCta, { props: { state, hasItems: true } })
    expect(w.find('button').exists()).toBe(false)
  })

  it('blocks confirming an order without items', () => {
    const w = mount(ManufacturingOrderCta, { props: { state: 'draft', hasItems: false } })
    expect(w.find('[data-test="confirm-order"]').attributes('disabled')).toBeDefined()
  })
})
