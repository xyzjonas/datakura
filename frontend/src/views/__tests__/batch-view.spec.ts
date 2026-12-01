import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, Suspense } from 'vue'
import BatchView from '../BatchView.vue'

const { getBatchMock, getItemsMock } = vi.hoisted(() => ({
  getBatchMock: vi.fn(),
  getItemsMock: vi.fn(),
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesPackagingGetBatch: getBatchMock,
  warehouseApiRoutesPackagingGetBatchItems: getItemsMock,
}))

vi.mock('@/composables/use-api', () => ({
  useApi: () => ({
    onResponse: (response: { data?: unknown; response: Response }) =>
      response.response.ok ? response.data : undefined,
  }),
}))

installQuasarPlugin()

const respond = (data: unknown, status = 200) => ({
  data: status === 200 ? { success: true, data } : undefined,
  error: status === 200 ? undefined : {},
  request: new Request('http://localhost/x'),
  response: new Response(null, { status }),
})

const batch = { id: 5, description: 'Fresh lot', primary_barcode: { code: 'BAT-5' } }

const stockItem = (id: number, product: string, location: string) => ({
  id,
  amount: 3,
  tracking_level: 'BATCH',
  product: { code: `P${id}`, name: product },
  location: { code: location, warehouse_name: 'W' },
  package: null,
  batch: { id: 5, primary_barcode: { code: 'BAT-5' } },
})

const mountView = async () => {
  const wrapper = mount(
    defineComponent({
      render: () => h(Suspense, null, { default: () => h(BatchView, { id: '5' }) }),
    }),
    { global: { stubs: { RouterLink: { template: '<a><slot /></a>' }, QBreadcrumbs: true } } },
  )
  await flushPromises()
  return wrapper
}

describe('BatchView', () => {
  beforeEach(() => {
    getBatchMock.mockReset()
    getItemsMock.mockReset()
  })

  it('loads the batch and its stock by id', async () => {
    getBatchMock.mockResolvedValue(respond(batch))
    getItemsMock.mockResolvedValue(respond([]))

    await mountView()

    expect(getBatchMock).toHaveBeenCalledWith({ path: { batch_id: 5 } })
    expect(getItemsMock).toHaveBeenCalledWith({ path: { batch_id: 5 } })
  })

  it('shows header and items with product and location', async () => {
    getBatchMock.mockResolvedValue(respond(batch))
    getItemsMock.mockResolvedValue(
      respond([stockItem(1, 'Šroub M8', 'A-01'), stockItem(2, 'Matice', 'B-02')]),
    )

    const wrapper = await mountView()

    expect(wrapper.get('[data-test="batch-code"]').text()).toBe('BAT-5')
    expect(wrapper.text()).toContain('Fresh lot')
    expect(wrapper.get('[data-test="items-count"]').text()).toContain('2')
    expect(wrapper.findAll('tbody tr')).toHaveLength(2)
    expect(wrapper.text()).toContain('Šroub M8')
    expect(wrapper.text()).toContain('B-02')
  })

  it('shows an empty state and falls back to the id without a barcode', async () => {
    getBatchMock.mockResolvedValue(respond({ ...batch, primary_barcode: null, description: null }))
    getItemsMock.mockResolvedValue(respond([]))

    const wrapper = await mountView()

    expect(wrapper.get('[data-test="batch-code"]').text()).toBe('#5')
    expect(wrapper.text()).toContain('Žádné zboží z této šarže')
  })

  it('renders a 404 for an unknown batch', async () => {
    getBatchMock.mockResolvedValue(respond(undefined, 404))
    getItemsMock.mockResolvedValue(respond(undefined, 404))

    const wrapper = await mountView()

    expect(wrapper.text()).toContain('ŠARŽE NENALEZENA')
    expect(wrapper.find('[data-test="batch-detail"]').exists()).toBe(false)
  })
})
