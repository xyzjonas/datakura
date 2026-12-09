import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import ExternalCodeInput from '../ExternalCodeInput.vue'

const { findInbound, findOutbound } = vi.hoisted(() => ({
  findInbound: vi.fn(),
  findOutbound: vi.fn(),
}))

vi.mock('@/client/sdk.gen', () => ({
  warehouseApiRoutesInboundOrdersGetInboundExternalCodeDuplicates: findInbound,
  warehouseApiRoutesOutboundOrdersGetOutboundExternalCodeDuplicates: findOutbound,
}))

installQuasarPlugin()

const found = [{ code: 'OV-1', state: 'submitted', type: 'outbound_order' }]

const mountInput = (props: { kind: 'inbound' | 'outbound' } & Record<string, unknown>) =>
  mount(ExternalCodeInput, { props: { modelValue: 'PO-1', ...props } })

describe('ExternalCodeInput', () => {
  beforeEach(() => {
    findInbound.mockReset().mockResolvedValue({ data: { data: [] } })
    findOutbound.mockReset().mockResolvedValue({ data: { data: found } })
  })

  it('warns about duplicates of the customer', async () => {
    const wrapper = mountInput({ kind: 'outbound', partyCode: 'C1', excludeCode: 'OV-9' })
    await flushPromises()

    expect(findOutbound).toHaveBeenCalledWith({
      query: { external_code: 'PO-1', customer_code: 'C1', exclude_code: 'OV-9' },
    })
    expect(wrapper.find('[data-test="external-code-warning"]').text()).toContain('OV-1')
  })

  it('uses the supplier endpoint for inbound orders', async () => {
    mountInput({ kind: 'inbound', partyCode: 'S1' })
    await flushPromises()

    expect(findInbound).toHaveBeenCalledTimes(1)
    expect(findOutbound).not.toHaveBeenCalled()
  })

  it.each([
    [{ modelValue: '' }],
    [{ modelValue: '   ' }],
    [{ modelValue: null }],
    [{ partyCode: undefined }],
  ])('skips the check for %j', async (override) => {
    const wrapper = mountInput({ kind: 'outbound', partyCode: 'C1', ...override })
    await flushPromises()

    expect(findOutbound).not.toHaveBeenCalled()
    expect(wrapper.find('[data-test="external-code-warning"]').exists()).toBe(false)
  })

  it('stays silent when the lookup fails', async () => {
    findOutbound.mockRejectedValue(new Error('boom'))
    const wrapper = mountInput({ kind: 'outbound', partyCode: 'C1' })
    await flushPromises()

    expect(wrapper.find('[data-test="external-code-warning"]').exists()).toBe(false)
  })
})
