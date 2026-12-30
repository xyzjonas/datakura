import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { Notify } from 'quasar'
import { describe, expect, it, vi } from 'vitest'
import type { OutboundOrderItemSchema } from '@/client'
import OutboundOrderItemUpsertDialog from '../OutboundOrderItemUpsertDialog.vue'

const clientMocks = vi.hoisted(() => ({
  override: vi.fn(),
  price: vi.fn(),
  codes: vi.fn(),
}))
vi.mock('@/client', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/client')>()),
  warehouseApiRoutesProductUpsertProductCustomerPriceOverride: clientMocks.override,
  warehouseApiRoutesProductGetProductSellingPrice: clientMocks.price,
  warehouseApiRoutesProductGetProductCustomerCodes: clientMocks.codes,
}))

installQuasarPlugin({ plugins: { Notify } })

const makeItem = (overrides: Partial<OutboundOrderItemSchema> = {}) =>
  ({
    index: 3,
    amount: 2,
    unit_price: 10,
    total_price: 20,
    document_unit_price: 10,
    document_total_price: 20,
    note: null,
    customer_product_code: null,
    product: { code: 'P1', name: 'Prod', unit: 'KS', base_price: 10, purchase_price: 4 },
    pricing_details: {
      base_price: 10,
      avg_purchase_price: 4,
      suggested_unit_price: 10,
      discount_percent: 0,
      reason: 'Base',
      source: 'BASE_PRICE',
    },
    ...overrides,
  }) as unknown as OutboundOrderItemSchema

const mountIt = (props: Record<string, unknown> = {}) =>
  mount(OutboundOrderItemUpsertDialog, {
    props: {
      show: true,
      currency: 'CZK',
      baseCurrency: 'CZK',

      exchangeRate: 1,
      customerCode: 'C1',
      ...props,
    },
    global: {
      stubs: {
        QDialog: { template: '<div><slot /></div>' },
        QCard: { template: '<div><slot /></div>' },
        ProductSearchSelect: true,
        RouterLink: true,
        ProductAvailability: true,
        ItemMarginSummary: true,
        OutboundItemRequirements: true,
        CustomerProductCodeInput: true,
        SellingPriceEditor: true,
      },
    },
  })

type Wrapper = ReturnType<typeof mountIt>

/** Runs the form validation (the submit handler does it as well) and submits. */
const submit = async (wrapper: Wrapper) => {
  const valid = await (
    wrapper.findComponent({ name: 'QForm' }).vm as unknown as {
      validate: () => Promise<boolean>
    }
  ).validate()
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  return valid
}

const amountInput = (w: Wrapper) =>
  w.findAll('input').find((i) => i.element.closest('label')?.textContent?.includes('Počet'))!

describe('OutboundOrderItemUpsertDialog - same form in both modes', () => {
  it.each([
    ['add', {}],
    ['edit', { item: makeItem() }],
  ])('%s mode renders the shared controls', (_mode, props) => {
    const wrapper = mountIt(props)
    expect(wrapper.text()).toContain('Celková cena')
    expect(wrapper.findComponent({ name: 'SellingPriceEditor' }).exists()).toBe(true)
    expect(wrapper.findComponent({ name: 'OutboundItemRequirements' }).exists()).toBe(true)
    expect(wrapper.find('[data-test="toggle-note"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="save"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="cancel"]').exists()).toBe(true)
  })

  it('"add and new" is an add-only action', () => {
    expect(mountIt().find('[data-test="save-and-new"]').exists()).toBe(true)
    expect(mountIt({ item: makeItem() }).find('[data-test="save-and-new"]').exists()).toBe(false)
  })

  it('edit mode locks the product, add mode offers the picker', () => {
    expect(mountIt({ item: makeItem() }).find('[data-test="locked-product"]').exists()).toBe(true)
    expect(mountIt().find('[data-test="locked-product"]').exists()).toBe(false)
  })
})

describe('OutboundOrderItemUpsertDialog - customer price button', () => {
  it.each([
    ['edit with customer', { item: makeItem(), customerCode: 'C1' }, true],
    ['edit without customer', { item: makeItem(), customerCode: undefined }, false],
    ['add without product', { customerCode: 'C1' }, false],
  ])('%s', (_name, props, expected) => {
    const editor = mountIt(props).findComponent({ name: 'SellingPriceEditor' })
    expect(editor.props('canPersistOverride')).toBe(expected)
  })

  it('persists the override immediately, without saving the item', async () => {
    clientMocks.override.mockResolvedValue({
      data: {
        data: {
          base_price: 10,
          final_price: 8,
          discount_percent: 0,
          reason: 'x',
          source: 'CUSTOMER_OVERRIDE',
        },
      },
      response: { ok: true },
    })
    const wrapper = mountIt({ item: makeItem() })
    await wrapper.findComponent({ name: 'SellingPriceEditor' }).vm.$emit('persistOverride')
    await flushPromises()
    expect(clientMocks.override).toHaveBeenCalledWith(
      expect.objectContaining({
        path: { product_code: 'P1' },
        body: { customer_code: 'C1', fixed_price: 10 },
      }),
    )
    expect(wrapper.emitted('save')).toBeUndefined()
  })
})

describe('OutboundOrderItemUpsertDialog - edit draft', () => {
  it('emits nothing until saved, then the draft incl. index', async () => {
    const wrapper = mountIt({ item: makeItem() })
    await amountInput(wrapper).setValue('5')
    expect(wrapper.emitted('save')).toBeUndefined()

    await submit(wrapper)

    const [payload, keepOpen] = wrapper.emitted('save')!.at(-1)!
    expect(payload).toMatchObject({ product_code: 'P1', amount: 5, index: 3 })
    expect(keepOpen).toBe(false)
  })

  it('does not mutate the item and drops the draft when reopened', async () => {
    const item = makeItem()
    const wrapper = mountIt({ item })
    await amountInput(wrapper).setValue('7')
    expect(item.amount).toBe(2)

    await wrapper.setProps({ show: false })
    await wrapper.setProps({ show: true })
    expect((amountInput(wrapper).element as HTMLInputElement).value).toBe('2')
  })

  it('stores a foreign-currency price as entered', async () => {
    const wrapper = mountIt({
      item: makeItem(),
      currency: 'EUR',
      exchangeRate: 25,
    })
    await submit(wrapper)
    expect(wrapper.emitted('save')!.at(-1)![0]).toMatchObject({
      total_price: null,
      document_total_price: 20,
    })
  })

  it.each([['0'], ['-1'], ['10000']])('amount %s blocks saving', async (value) => {
    const wrapper = mountIt({ item: makeItem() })
    await amountInput(wrapper).setValue(value)
    expect(await submit(wrapper)).toBe(false)
    expect(wrapper.emitted('save')).toBeUndefined()
  })
})
