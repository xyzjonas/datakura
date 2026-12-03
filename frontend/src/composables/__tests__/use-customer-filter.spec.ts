import type { CustomerSchema } from '@/client'
import { flushPromises } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

import { useCustomerFilter } from '../use-customer-filter'

const mocks = vi.hoisted(() => ({
  getCustomer: vi.fn(),
  replace: vi.fn(),
  customerCode: null as unknown,
  query: {} as Record<string, string>,
}))

vi.mock('@/client/sdk.gen', () => ({
  warehouseApiRoutesCustomerGetCustomer: mocks.getCustomer,
}))

vi.mock('@/composables/query/use-products-query', () => ({
  useQueryProducts: () => ({ customerCode: mocks.customerCode }),
}))

vi.mock('vue-router', () => ({
  useRouter: () => ({
    replace: mocks.replace,
    currentRoute: { value: { query: mocks.query } },
  }),
}))

const customer = { code: 'CUS-001', name: 'Acme' } as CustomerSchema

const okResponse = { response: { ok: true }, data: { data: customer } }

describe('useCustomerFilter', () => {
  beforeEach(() => {
    mocks.getCustomer.mockReset()
    mocks.replace.mockReset()
    mocks.customerCode = ref<string | null>(null)
    mocks.query = { customer: 'CUS-001', search: 'x' }
  })

  it('has no filter and does not fetch without a code in the URL', async () => {
    const { customerFilter } = useCustomerFilter()
    await flushPromises()
    expect(customerFilter.value).toBeUndefined()
    expect(mocks.getCustomer).not.toHaveBeenCalled()
  })

  it('restores the customer from the URL code', async () => {
    mocks.customerCode = ref('CUS-001')
    mocks.getCustomer.mockResolvedValue(okResponse)
    const { customerFilter } = useCustomerFilter()
    await flushPromises()
    expect(mocks.getCustomer).toHaveBeenCalledWith({ path: { customer_code: 'CUS-001' } })
    expect(customerFilter.value).toEqual(customer)
  })

  it.each([
    ['not found', { response: { ok: false, status: 404 }, data: undefined }],
    ['empty payload', { response: { ok: true }, data: undefined }],
  ])('ignores an unknown code (%s) and clears it via replace', async (_name, response) => {
    mocks.customerCode = ref('NOPE')
    mocks.getCustomer.mockResolvedValue(response)
    const { customerFilter } = useCustomerFilter()
    await flushPromises()
    expect(customerFilter.value).toBeUndefined()
    expect(mocks.replace).toHaveBeenCalledWith({ query: { search: 'x' } })
  })

  it('writes the code on select and clears it without refetching', async () => {
    const { customerFilter, customerCode } = useCustomerFilter()
    customerFilter.value = customer
    await flushPromises()
    expect(customerCode.value).toBe('CUS-001')
    expect(mocks.getCustomer).not.toHaveBeenCalled()

    customerFilter.value = undefined
    await flushPromises()
    expect(customerCode.value).toBeNull()
  })

  it('resolves again when the code changes (browser back)', async () => {
    mocks.getCustomer.mockResolvedValue(okResponse)
    const { customerFilter, customerCode } = useCustomerFilter()
    customerCode.value = 'CUS-001'
    await flushPromises()
    expect(customerFilter.value).toEqual(customer)
    customerCode.value = null
    await flushPromises()
    expect(customerFilter.value).toBeUndefined()
  })
})
