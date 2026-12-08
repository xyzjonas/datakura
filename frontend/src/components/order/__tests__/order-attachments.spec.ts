import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import OrderAttachments from '../OrderAttachments.vue'

installQuasarPlugin()

const sdk = vi.hoisted(() => ({
  listInboundOrderAttachments: vi.fn(),
  addInboundOrderAttachment: vi.fn(),
  deleteInboundOrderAttachment: vi.fn(),
  listOutboundOrderAttachments: vi.fn(),
  addOutboundOrderAttachment: vi.fn(),
  deleteOutboundOrderAttachment: vi.fn(),
  listManufacturingOrderAttachments: vi.fn(),
  addManufacturingOrderAttachment: vi.fn(),
  deleteManufacturingOrderAttachment: vi.fn(),
}))
vi.mock('@/client/sdk.gen', () => sdk)

const ok = (data: unknown) => ({ response: { ok: true }, data })
const item = { id: 1, name: 'a.pdf', url: '/media/a.pdf', type: 'other', size: 3, created: '' }

const mountIt = (kind: 'inbound' | 'outbound' | 'manufacturing' = 'inbound') =>
  mount(OrderAttachments, { props: { kind, orderCode: 'OV1' } })

describe('OrderAttachments', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    sdk.listInboundOrderAttachments.mockResolvedValue(ok({ data: [item] }))
    sdk.listOutboundOrderAttachments.mockResolvedValue(ok({ data: [] }))
    sdk.deleteInboundOrderAttachment.mockResolvedValue(ok({}))
  })

  it('lists attachments as links opening in a new tab', async () => {
    const wrapper = mountIt()
    await flushPromises()

    const link = wrapper.get('a.link')
    expect(link.text()).toBe('a.pdf')
    expect(link.attributes('href')).toBe('/media/a.pdf')
    expect(link.attributes('target')).toBe('_blank')
  })

  it('shows an empty hint and uses the SDK of the given kind', async () => {
    const wrapper = mountIt('outbound')
    await flushPromises()

    expect(sdk.listOutboundOrderAttachments).toHaveBeenCalledWith({ path: { order_code: 'OV1' } })
    expect(wrapper.text()).toContain('Žádné přílohy')
  })

  it('deletes an attachment and reloads the list', async () => {
    const wrapper = mountIt()
    await flushPromises()
    sdk.listInboundOrderAttachments.mockResolvedValue(ok({ data: [] }))

    await wrapper.get('button[class*="negative"], .text-negative').trigger('click')
    await flushPromises()

    expect(sdk.deleteInboundOrderAttachment).toHaveBeenCalledWith({
      path: { order_code: 'OV1', attachment_id: 1 },
    })
    expect(wrapper.text()).toContain('Žádné přílohy')
  })
})
