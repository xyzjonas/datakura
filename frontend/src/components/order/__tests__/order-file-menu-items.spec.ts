import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { Notify } from 'quasar'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import OrderFileMenuItems from '../OrderFileMenuItems.vue'

installQuasarPlugin({ plugins: { Notify } })

const sdk = vi.hoisted(() => ({
  warehouseApiRoutesInboundOrdersExportInboundOrder: vi.fn(),
  warehouseApiRoutesInboundOrdersImportInboundOrder: vi.fn(),
  warehouseApiRoutesOutboundCalculationsExportOutboundCalculation: vi.fn(),
  warehouseApiRoutesOutboundCalculationsImportOutboundCalculation: vi.fn(),
  warehouseApiRoutesOutboundOrdersExportOutboundOrder: vi.fn(),
  warehouseApiRoutesOutboundOrdersImportOutboundOrder: vi.fn(),
}))
vi.mock('@/client/sdk.gen', () => sdk)

const router = vi.hoisted(() => ({
  goToOrderOut: vi.fn(),
  goToOrderIn: vi.fn(),
  goToCalculation: vi.fn(),
}))
vi.mock('@/composables/use-app-router', () => ({ useAppRouter: () => router }))

const KINDS = [
  {
    kind: 'outbound_order',
    exportFn: 'warehouseApiRoutesOutboundOrdersExportOutboundOrder',
    importFn: 'warehouseApiRoutesOutboundOrdersImportOutboundOrder',
    path: { order_code: 'OP1' },
    navigate: 'goToOrderOut',
  },
  {
    kind: 'outbound_calculation',
    exportFn: 'warehouseApiRoutesOutboundCalculationsExportOutboundCalculation',
    importFn: 'warehouseApiRoutesOutboundCalculationsImportOutboundCalculation',
    path: { calculation_code: 'OP1' },
    navigate: 'goToCalculation',
  },
  {
    kind: 'inbound_order',
    exportFn: 'warehouseApiRoutesInboundOrdersExportInboundOrder',
    importFn: 'warehouseApiRoutesInboundOrdersImportInboundOrder',
    path: { order_code: 'OP1' },
    navigate: 'goToOrderIn',
  },
] as const

const mountIt = (kind: (typeof KINDS)[number]['kind']) =>
  mount(OrderFileMenuItems, { props: { kind, code: 'OP1' } })

describe('OrderFileMenuItems', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    URL.createObjectURL = vi.fn(() => 'blob:json')
    URL.revokeObjectURL = vi.fn()
  })

  it('renders export and import entries', () => {
    const wrapper = mountIt('outbound_order')

    expect(wrapper.find('[data-test="order-export"]').text()).toContain('Exportovat (JSON)')
    expect(wrapper.find('[data-test="order-import"]').text()).toContain('Importovat (JSON)')
  })

  it.each(KINDS)('$kind: export downloads <code>.json as blob', async (cfg) => {
    sdk[cfg.exportFn].mockResolvedValue({ data: new Blob(['{}']), response: { ok: true } })
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    const wrapper = mountIt(cfg.kind)

    await wrapper.get('[data-test="order-export"]').trigger('click')
    await flushPromises()

    expect(sdk[cfg.exportFn]).toHaveBeenCalledWith({ path: cfg.path, parseAs: 'blob' })
    expect(click).toHaveBeenCalledOnce()
    expect(URL.createObjectURL).toHaveBeenCalled()
    click.mockRestore()
  })

  it('export failure creates no download', async () => {
    sdk.warehouseApiRoutesOutboundOrdersExportOutboundOrder.mockResolvedValue({
      error: { detail: 'x' },
      response: { ok: false },
    })
    const wrapper = mountIt('outbound_order')

    await wrapper.get('[data-test="order-export"]').trigger('click')
    await flushPromises()

    expect(URL.createObjectURL).not.toHaveBeenCalled()
  })

  it.each(KINDS)('$kind: picked file is imported, then detail opens', async (cfg) => {
    sdk[cfg.importFn].mockResolvedValue({
      data: { data: { code: 'NEW-1' } },
      response: { ok: true },
    })
    const input = document.createElement('input')
    const file = new File(['{}'], 'o.json', { type: 'application/json' })
    Object.defineProperty(input, 'files', { value: [file] })
    vi.spyOn(input, 'click').mockImplementation(() => {})
    const wrapper = mountIt(cfg.kind)
    vi.spyOn(document, 'createElement').mockReturnValueOnce(input)

    await wrapper.get('[data-test="order-import"]').trigger('click')
    input.onchange?.(new Event('change'))
    await flushPromises()

    expect(sdk[cfg.importFn]).toHaveBeenCalledWith({ body: { file } })
    expect(router[cfg.navigate]).toHaveBeenCalledWith('NEW-1')
    vi.restoreAllMocks()
  })

  it('failed import does not navigate', async () => {
    sdk.warehouseApiRoutesOutboundOrdersImportOutboundOrder.mockResolvedValue({
      error: { detail: 'bad' },
      response: { ok: false },
    })
    const input = document.createElement('input')
    Object.defineProperty(input, 'files', { value: [new File(['x'], 'o.json')] })
    vi.spyOn(input, 'click').mockImplementation(() => {})
    const wrapper = mountIt('outbound_order')
    vi.spyOn(document, 'createElement').mockReturnValueOnce(input)

    await wrapper.get('[data-test="order-import"]').trigger('click')
    input.onchange?.(new Event('change'))
    await flushPromises()

    expect(router.goToOrderOut).not.toHaveBeenCalled()
    vi.restoreAllMocks()
  })

  it('cancelling the file dialog imports nothing', async () => {
    const input = document.createElement('input')
    vi.spyOn(input, 'click').mockImplementation(() => {})
    const wrapper = mountIt('inbound_order')
    vi.spyOn(document, 'createElement').mockReturnValueOnce(input)

    await wrapper.get('[data-test="order-import"]').trigger('click')
    input.onchange?.(new Event('change'))
    await flushPromises()

    expect(sdk.warehouseApiRoutesInboundOrdersImportInboundOrder).not.toHaveBeenCalled()
    vi.restoreAllMocks()
  })
})
