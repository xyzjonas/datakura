import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import type { CustomerSchema } from '@/client'
import CustomerCard from '../CustomerCard.vue'
import CustomerFlagsPanel from '../CustomerFlagsPanel.vue'
import CustomerIdentityPanel from '../CustomerIdentityPanel.vue'
import CustomerProfileHeader from '../CustomerProfileHeader.vue'
import CustomerQuickFacts from '../CustomerQuickFacts.vue'
import CustomerTermsPanel from '../CustomerTermsPanel.vue'
import CustomerUpsertDialog from '../CustomerUpsertDialog.vue'
import CustomerWorkspaceTabs from '../CustomerWorkspaceTabs.vue'
import { CUSTOMER_FLAGS } from '../customer-flags'

installQuasarPlugin()

const patchFlags = vi.hoisted(() => vi.fn())
const onResponse = vi.hoisted(() => vi.fn())

const quickSellStart = vi.hoisted(() => vi.fn())
const quickSellError = vi.hoisted(() => ({ value: null as string | null }))
vi.mock('@/composables/use-quick-sell', async () => {
  const { ref } = await import('vue')
  return {
    useQuickSell: () => ({
      start: quickSellStart,
      loading: ref(false),
      error: ref(quickSellError.value),
    }),
  }
})

vi.mock('@/client', () => ({
  warehouseApiRoutesCustomerPatchCustomerFlags: patchFlags,
  warehouseApiRoutesProductGetDiscountGroups: vi.fn().mockResolvedValue({ data: { data: [] } }),
}))
vi.mock('@/composables/use-api', () => ({ useApi: () => ({ onResponse }) }))

const makeCustomer = (overrides: Partial<CustomerSchema> = {}): CustomerSchema =>
  ({
    code: 'ASF',
    name: 'A.S.F. FISCHER',
    customer_type: 'FIRMA',
    price_type: 'FIRMY',
    state: 'NL',
    email: 'info@asf.nl',
    phone: '+31 123',
    invoice_emails: 'a@asf.nl, b@asf.nl',
    invoice_due_days: 30,
    block_after_due_days: 30,
    group: { code: 'G', name: 'Skupina' },
    discount_group: null,
    default_payment_method: null,
    is_self: false,
    is_supplier: false,
    is_deleted: false,
    ...Object.fromEntries(CUSTOMER_FLAGS.map((f) => [f.key, false])),
    is_valid: true,
    ...overrides,
  }) as unknown as CustomerSchema

const toggle = (wrapper: VueWrapper, key: string) =>
  wrapper
    .findAllComponents({ name: 'QToggle' })
    .find((w) => w.attributes('data-test') === `flag-${key}`)!

const stubs = { CustomerWorkspaceTabs: true }

describe('CustomerProfileHeader badges', () => {
  it.each([
    [{}, []],
    [{ is_valid: false }, ['Neaktivní']],
    [{ is_deleted: true }, ['Smazaný']],
    [{ is_self: true }, ['Naše firma']],
    [{ is_valid: false, is_deleted: true }, ['Neaktivní', 'Smazaný']],
  ])('%j shows badges %j (never "Aktivní")', (overrides, expected) => {
    const wrapper = mount(CustomerProfileHeader, {
      props: { customer: makeCustomer(overrides) },
      global: { stubs },
    })
    const badges = wrapper.findAll('.q-badge').map((b) => b.text())
    expect(badges).toEqual(expected)
  })

  it('emits edit', async () => {
    const wrapper = mount(CustomerProfileHeader, { props: { customer: makeCustomer() } })
    await wrapper.get('[data-test="edit-btn"]').trigger('click')
    expect(wrapper.emitted('edit')).toHaveLength(1)
  })

  it('starts a quick sale for the customer', async () => {
    quickSellError.value = null
    const wrapper = mount(CustomerProfileHeader, { props: { customer: makeCustomer() } })
    await wrapper.get('[data-test="quick-order-btn"]').trigger('click')
    expect(quickSellStart).toHaveBeenCalledWith('ASF')
    expect(wrapper.find('[data-test="quick-sell-error"]').exists()).toBe(false)
  })

  it('shows a failed quick sale inline', () => {
    quickSellError.value = 'Zákazník nenalezen'
    const wrapper = mount(CustomerProfileHeader, { props: { customer: makeCustomer() } })
    expect(wrapper.get('[data-test="quick-sell-error"]').text()).toBe('Zákazník nenalezen')
    quickSellError.value = null
  })
})

describe('CustomerQuickFacts', () => {
  it('renders the five facts', () => {
    const wrapper = mount(CustomerQuickFacts, { props: { customer: makeCustomer() } })
    expect(wrapper.get('[data-test="fact-discount"]').text()).toBe('Bez slevy')
    expect(wrapper.get('[data-test="fact-role"]').text()).toBe('Odběratel')
    expect(wrapper.get('[data-test="fact-payment"]').text()).toBe('—')
    expect(wrapper.get('[data-test="fact-type"]').text()).toBe('Firma')
    expect(wrapper.get('[data-test="fact-country"]').text()).toContain('Nizozemsko')
  })

  it.each([
    [{ is_supplier: true }, 'Dodavatel'],
    [{ is_supplier: false }, 'Odběratel'],
  ])('role for %j is %s', (overrides, role) => {
    const wrapper = mount(CustomerQuickFacts, { props: { customer: makeCustomer(overrides) } })
    expect(wrapper.get('[data-test="fact-role"]').text()).toBe(role)
  })

  it('renders an icon tile for every fact', () => {
    const wrapper = mount(CustomerQuickFacts, { props: { customer: makeCustomer() } })
    expect(wrapper.findAllComponents({ name: 'QIcon' })).toHaveLength(5)
  })

  it('falls back to a dash without country', () => {
    const wrapper = mount(CustomerQuickFacts, {
      props: { customer: makeCustomer({ state: '' }) },
    })
    expect(wrapper.get('[data-test="fact-country"]').text()).toBe('—')
  })
})

describe('read-only panels', () => {
  it.each([
    [CustomerIdentityPanel, 'edit-identity'],
    [CustomerTermsPanel, 'edit-terms'],
    [CustomerFlagsPanel, 'edit-flags'],
  ])('pen icon emits edit (%#)', async (component, testId) => {
    const wrapper = mount(component, {
      props: { customer: makeCustomer(), modelValue: makeCustomer() },
    })
    await wrapper.get(`[data-test="${testId}"]`).trigger('click')
    expect(wrapper.emitted('edit')).toHaveLength(1)
  })

  it('links e-mail, phone and every billing address', () => {
    const wrapper = mount(CustomerIdentityPanel, { props: { customer: makeCustomer() } })
    const hrefs = wrapper.findAll('a').map((a) => a.attributes('href'))
    expect(hrefs).toEqual([
      'mailto:info@asf.nl',
      'tel:+31 123',
      'mailto:a@asf.nl',
      'mailto:b@asf.nl',
    ])
  })

  it('shows dashes for missing values', () => {
    const wrapper = mount(CustomerTermsPanel, {
      props: { customer: makeCustomer({ currency: null, note: null }) },
    })
    expect(wrapper.text()).toContain('—')
    expect(wrapper.text()).toContain('Bez slevy')
  })
})

describe('CustomerCard group', () => {
  it.each([
    [{ code: 'G', name: 'Skupina' }, 'Skupina'],
    [null, 'Žádná skupina'],
  ])('renders group %j as "%s"', (group, label) => {
    const wrapper = mount(CustomerCard, {
      props: { customer: makeCustomer({ group } as Partial<CustomerSchema>), title: 'T' },
    })
    expect(wrapper.text()).toContain(label)
  })
})

describe('CustomerFlagsPanel toggles', () => {
  beforeEach(() => {
    patchFlags.mockReset()
    onResponse.mockReset()
  })

  it('patches only the toggled flag and adopts the response', async () => {
    const updated = makeCustomer({ is_supplier: true })
    patchFlags.mockResolvedValue({})
    onResponse.mockReturnValue({ data: updated })
    const wrapper = mount(CustomerFlagsPanel, { props: { modelValue: makeCustomer() } })

    toggle(wrapper, 'is_supplier').vm.$emit('update:modelValue', true)
    await flushPromises()

    expect(patchFlags).toHaveBeenCalledWith({
      path: { customer_code: 'ASF' },
      body: { is_supplier: true },
    })
    expect(wrapper.emitted('update:modelValue')![0]).toEqual([updated])
  })

  it('keeps the stored value when the request is rejected', async () => {
    patchFlags.mockResolvedValue({})
    onResponse.mockReturnValue(undefined)
    const wrapper = mount(CustomerFlagsPanel, { props: { modelValue: makeCustomer() } })

    toggle(wrapper, 'is_self').vm.$emit('update:modelValue', true)
    await flushPromises()

    expect(wrapper.emitted('update:modelValue')).toBeUndefined()
    expect(toggle(wrapper, 'is_self').props('modelValue')).toBe(false)
  })

  it('disables the switch while its request is in flight', async () => {
    let resolve!: (v: unknown) => void
    patchFlags.mockReturnValue(new Promise((r) => (resolve = r)))
    onResponse.mockReturnValue(undefined)
    const wrapper = mount(CustomerFlagsPanel, { props: { modelValue: makeCustomer() } })
    const valid = () => toggle(wrapper, 'is_valid')

    valid().vm.$emit('update:modelValue', true)
    await flushPromises()
    expect(valid().props('disable')).toBe(true)

    resolve({})
    await flushPromises()
    expect(valid().props('disable')).toBe(false)
  })
})

describe('CustomerUpsertDialog', () => {
  const mountDialog = (props: Record<string, unknown> = {}) =>
    mount(CustomerUpsertDialog, {
      props: {
        show: true,
        modelValue: {
          code: 'ASF',
          name: 'Fischer',
          customer_type: 'FIRMA',
          price_type: 'FIRMY',
          customer_group_code: 'G',
        },
        ...props,
      },
      global: { stubs: { teleport: true, QDialog: { template: '<div><slot /></div>' } } },
    })

  it('shows the subtitle with name and code', () => {
    expect(mountDialog().get('[data-test="subtitle"]').text()).toBe('Fischer · Kód: ASF')
  })

  it.each(['identity', 'terms', 'flags'])('opens on the %s tab', (tab) => {
    const wrapper = mountDialog({ tab })
    expect(wrapper.findComponent({ name: 'QTabs' }).props('modelValue')).toBe(tab)
  })

  it('has three tabs', () => {
    expect(mountDialog().findAll('[data-test^="dialog-tab-"]')).toHaveLength(3)
  })
})

const isAdmin = ref(true)
vi.mock('@/composables/use-auth', () => ({ useAuth: () => ({ isAdmin }) }))

describe('CustomerWorkspaceTabs', () => {
  beforeEach(() => {
    isAdmin.value = true
  })

  const tabNames = (customer: CustomerSchema) =>
    mount(CustomerWorkspaceTabs, {
      props: { customer, contacts: [] },
      global: { stubs: { QTabPanels: true, CustomerContactsTab: true } },
    })
      .findAll('[data-test^="tab-"]')
      .map((t) => t.attributes('data-test'))

  it('buyers get orders, quotes and contacts', () => {
    expect(tabNames(makeCustomer())).toEqual(['tab-orders', 'tab-quotes', 'tab-contacts'])
  })

  it('non-admin buyers get no quotes tab', () => {
    isAdmin.value = false
    expect(tabNames(makeCustomer())).toEqual(['tab-orders', 'tab-contacts'])
  })

  it('suppliers have no quotes tab', () => {
    expect(tabNames(makeCustomer({ is_supplier: true }))).toEqual(['tab-orders', 'tab-contacts'])
  })
})
