import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import StockAdjustmentsTable from '../StockAdjustmentsTable.vue'

installQuasarPlugin()
enableAutoUnmount(afterEach)

const mocks = vi.hoisted(() => ({ list: vi.fn(), approve: vi.fn(), reject: vi.fn() }))

vi.mock('@/client', () => ({
  warehouseApiRoutesStockAdjustmentsListStockAdjustments: mocks.list,
  warehouseApiRoutesStockAdjustmentsApproveStockAdjustment: mocks.approve,
  warehouseApiRoutesStockAdjustmentsRejectStockAdjustment: mocks.reject,
  warehouseApiRoutesUsersGetUsers: vi
    .fn()
    .mockResolvedValue({ response: { ok: true }, data: { data: [] } }),
}))

vi.mock('@/composables/use-api', () => ({
  useApi: () => ({
    onResponse: (r: { response: { ok: boolean }; data?: unknown }) =>
      r.response.ok ? r.data : undefined,
  }),
}))

vi.mock('@/composables/use-auth', () => ({ useAuth: () => ({ isAdmin: { value: false } }) }))

const row = (over: Record<string, unknown>) => ({
  id: 1,
  created: '2026-01-02T10:00:00Z',
  item_id: 5,
  product_code: 'P1',
  product_name: 'Šroub',
  unit_of_measure: 'ks',
  location_code: 'A-01',
  delta: '-2.0000',
  note: '',
  status: 'pending',
  requested_by: 'bob',
  ...over,
})

const mountTable = async (canConfirm: boolean) => {
  const w = mount(StockAdjustmentsTable, {
    props: { canConfirm },
    global: { stubs: { RouterLink: { template: '<a><slot /></a>' } } },
  })
  await flushPromises()
  return w
}

beforeEach(() => {
  vi.resetAllMocks()
  mocks.list.mockResolvedValue({
    response: { ok: true },
    data: {
      data: {
        count: 2,
        items: [row({ id: 1 }), row({ id: 2, status: 'confirmed', decided_by: 'admin' })],
      },
    },
  })
  mocks.approve.mockResolvedValue({ response: { ok: true }, data: { data: {} } })
})

describe('StockAdjustmentsTable', () => {
  it('offers approve / reject for pending rows only to users who can confirm', async () => {
    const w = await mountTable(true)
    expect(w.findAll('[data-test="adjustment-approve"]')).toHaveLength(1)
    expect(w.findAll('[data-test="adjustment-reject"]')).toHaveLength(1)
    expect(w.findAll('[data-test="adjustment-status"]')).toHaveLength(2)
  })

  it('hides the decision buttons from other users', async () => {
    const w = await mountTable(false)
    expect(w.find('[data-test="adjustment-approve"]').exists()).toBe(false)
    expect(w.find('[data-test="adjustment-reject"]').exists()).toBe(false)
  })

  it('approving refetches the list and notifies the parent', async () => {
    const w = await mountTable(true)
    await w.find('[data-test="adjustment-approve"]').trigger('click')
    await flushPromises()

    expect(mocks.approve).toHaveBeenCalledWith({ path: { adjustment_id: 1 }, body: { note: '' } })
    expect(mocks.list).toHaveBeenCalledTimes(2)
    expect(w.emitted('changed')).toHaveLength(1)
  })

  it('does not refetch when the approval fails', async () => {
    mocks.approve.mockResolvedValue({
      response: { ok: false, status: 409, statusText: 'Conflict' },
      error: {},
    })
    const w = await mountTable(true)
    await w.find('[data-test="adjustment-approve"]').trigger('click')
    await flushPromises()

    expect(mocks.list).toHaveBeenCalledTimes(1)
    expect(w.emitted('changed')).toBeUndefined()
  })
})
