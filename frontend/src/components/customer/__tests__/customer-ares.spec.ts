import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { CustomerCreateOrUpdateSchema } from '@/client'
import CustomerUpsertIdentityTab from '../CustomerUpsertIdentityTab.vue'

installQuasarPlugin()

const getAres = vi.hoisted(() => vi.fn())
const onResponse = vi.hoisted(() => vi.fn())

vi.mock('@/client', () => ({ warehouseApiRoutesCustomerGetAresCompany: getAres }))
vi.mock('@/composables/use-api', () => ({ useApi: () => ({ onResponse }) }))

const makeForm = (overrides: Partial<CustomerCreateOrUpdateSchema> = {}) =>
  ({
    code: 'MINE',
    name: '',
    customer_type: 'OSOBA',
    price_type: 'FIRMY',
    state: 'DE',
    identification: '',
    email: 'keep@me.cz',
    ...overrides,
  }) as CustomerCreateOrUpdateSchema

const mountTab = (form: CustomerCreateOrUpdateSchema) =>
  mount(CustomerUpsertIdentityTab, {
    props: { modelValue: form },
    global: { stubs: { CountrySelect: true } },
  })

const company = {
  name: 'Alza.cz a.s.',
  identification: '27082440',
  tax_identification: 'CZ27082440',
  street: 'Jateční 1522/33',
  city: 'Praha',
  postal_code: '170 00',
  state: 'CZ',
}

describe('CustomerUpsertIdentityTab ARES lookup', () => {
  beforeEach(() => {
    getAres.mockReset()
    onResponse.mockReset()
    onResponse.mockImplementation((r) => r.data)
  })

  it.each(['', 'abc', '123456789'])('disables the button for invalid IČO %j', (ico) => {
    const wrapper = mountTab(makeForm({ identification: ico }))
    expect(wrapper.find('[data-test="ares-btn"]').attributes('disabled')).toBeDefined()
  })

  it('prefills the form and keeps untouched fields', async () => {
    getAres.mockResolvedValue({ data: { data: company } })
    const form = makeForm({ identification: '27082440' })
    const wrapper = mountTab(form)
    await wrapper.find('[data-test="ares-btn"]').trigger('click')
    await flushPromises()

    expect(getAres).toHaveBeenCalledWith({ path: { ico: '27082440' } })
    expect(form).toMatchObject({ ...company })
    expect(form.code).toBe('MINE')
    expect(form.customer_type).toBe('OSOBA')
    expect(form.email).toBe('keep@me.cz')
  })

  it('does not overwrite fields with values ARES did not deliver', async () => {
    getAres.mockResolvedValue({
      data: { data: { ...company, tax_identification: null, street: null } },
    })
    const form = makeForm({ identification: '27082440', street: 'Mine 1' })
    await mountTab(form).find('[data-test="ares-btn"]').trigger('click')
    await flushPromises()
    expect(form.street).toBe('Mine 1')
    expect(form.name).toBe('Alza.cz a.s.')
  })

  it('leaves the form untouched on an error response', async () => {
    getAres.mockResolvedValue({ data: undefined })
    onResponse.mockReturnValue(undefined)
    const form = makeForm({ identification: '27082440' })
    await mountTab(form).find('[data-test="ares-btn"]').trigger('click')
    await flushPromises()
    expect(form.name).toBe('')
    expect(form.state).toBe('DE')
  })
})
