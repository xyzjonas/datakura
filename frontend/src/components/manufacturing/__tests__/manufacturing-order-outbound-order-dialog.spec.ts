import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import ManufacturingOrderOutboundOrderDialog from '../ManufacturingOrderOutboundOrderDialog.vue'

installQuasarPlugin()

vi.mock('@/client/sdk.gen', () => ({
  warehouseApiRoutesOutboundOrdersGetOutboundOrders: vi.fn(),
}))

const SelectStub = {
  props: ['modelValue'],
  emits: ['update:modelValue'],
  template: '<div data-testid="select">{{ modelValue?.code }}</div>',
}

const mountDialog = (current: { code: string; customer_name: string } | null) =>
  mount(ManufacturingOrderOutboundOrderDialog, {
    props: { show: true, current },
    global: {
      stubs: {
        QDialog: { template: '<div><slot /></div>' },
        OutboundOrderSearchSelect: SelectStub,
      },
    },
  })

describe('ManufacturingOrderOutboundOrderDialog', () => {
  it('saves the current link unchanged', async () => {
    const w = mountDialog({ code: 'OP-1', customer_name: 'ACME' })
    await w.find('button.q-btn[class*="bg-primary"]').trigger('click')
    expect(w.emitted('save')).toEqual([['OP-1']])
  })

  it('saves another selected order', async () => {
    const w = mountDialog(null)
    w.getComponent(SelectStub).vm.$emit('update:modelValue', { code: 'OP-2', customer_name: 'X' })
    await w.vm.$nextTick()
    await w.find('button.q-btn[class*="bg-primary"]').trigger('click')
    expect(w.emitted('save')).toEqual([['OP-2']])
  })

  it('detaches when cleared', async () => {
    const w = mountDialog({ code: 'OP-1', customer_name: 'ACME' })
    w.getComponent(SelectStub).vm.$emit('update:modelValue', null)
    await w.vm.$nextTick()
    await w.find('button.q-btn[class*="bg-primary"]').trigger('click')
    expect(w.emitted('save')).toEqual([[null]])
  })
})
