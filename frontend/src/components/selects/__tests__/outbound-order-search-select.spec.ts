import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import OutboundOrderSearchSelect from '../OutboundOrderSearchSelect.vue'

installQuasarPlugin()

const { getOrders } = vi.hoisted(() => ({ getOrders: vi.fn() }))

vi.mock('@/client/sdk.gen', () => ({
  warehouseApiRoutesOutboundOrdersGetOutboundOrders: getOrders,
}))

const QSelectStub = {
  props: ['modelValue', 'options'],
  emits: ['filter', 'update:modelValue'],
  template: `<div>
    <span v-for="opt in options" :key="opt.code" data-testid="opt">{{ opt.code }}|{{ opt.customer_name }}</span>
  </div>`,
}

const search = async (text: string) => {
  const wrapper = mount(OutboundOrderSearchSelect, {
    props: { modelValue: null },
    global: { stubs: { QSelect: QSelectStub } },
  })
  const update = vi.fn((cb: () => void) => cb())
  const abort = vi.fn()
  wrapper.getComponent(QSelectStub).vm.$emit('filter', text, update, abort)
  await flushPromises()
  return { wrapper, update, abort }
}

describe('OutboundOrderSearchSelect', () => {
  beforeEach(() => getOrders.mockReset())

  it('maps found orders to code + customer name', async () => {
    getOrders.mockResolvedValue({
      data: { data: [{ code: 'OP-1', customer: { name: 'ACME' } }] },
    })
    const { wrapper } = await search('OP')
    expect(getOrders).toHaveBeenCalledWith({
      query: { search_term: 'OP', ordering: '-created', page_size: 10 },
    })
    expect(wrapper.findAll('[data-testid="opt"]').map((o) => o.text())).toEqual(['OP-1|ACME'])
  })

  it('loads the newest orders on empty input', async () => {
    getOrders.mockResolvedValue({
      data: { data: [{ code: 'OP-9', customer: { name: 'NEW' } }] },
    })
    const { wrapper, abort } = await search('')
    expect(getOrders).toHaveBeenCalledWith({
      query: { search_term: undefined, ordering: '-created', page_size: 10 },
    })
    expect(abort).not.toHaveBeenCalled()
    expect(wrapper.findAll('[data-testid="opt"]').map((o) => o.text())).toEqual(['OP-9|NEW'])
  })

  it('aborts on API error and limits the results', async () => {
    getOrders.mockResolvedValueOnce({ error: { detail: 'x' } })
    const failed = await search('OP')
    expect(failed.abort).toHaveBeenCalled()

    const many = Array.from({ length: 25 }, (_, i) => ({
      code: `OP-${i}`,
      customer: { name: 'ACME' },
    }))
    getOrders.mockResolvedValueOnce({ data: { data: many } })
    const { wrapper } = await search('OP')
    expect(wrapper.findAll('[data-testid="opt"]')).toHaveLength(10)
  })
})
