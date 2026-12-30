import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { provideOutboundDocumentKind } from '@/composables/use-outbound-document-api'
import type { OutboundOrderItemSchema } from '@/client'
import OutboundOrderItemRowCompact from '../OutboundOrderItemRowCompact.vue'
import ConfirmDialog from '../../ConfirmDialog.vue'
import CloseIconButton from '../../common/buttons/CloseIconButton.vue'

const cardLayout = vi.hoisted(() => ({ current: null as unknown as { value: boolean } }))
vi.mock('@/composables/use-order-item-card-layout', async () => {
  const { ref } = await import('vue')
  cardLayout.current = ref(false)
  return { useOrderItemCardLayout: () => cardLayout.current }
})

installQuasarPlugin()

const makeItem = (unit: number, purchase: number, amount = 2) =>
  ({
    index: 0,
    amount,
    unit_price: unit,
    total_price: unit * amount,
    document_unit_price: unit,
    document_total_price: unit * amount,
    kept_amount: amount,
    kept_total_price: unit * amount,
    kept_document_total_price: unit * amount,
    product: { code: 'P1', name: 'Prod', unit: 'KS', base_price: unit, purchase_price: purchase },
    pricing_details: {
      base_price: unit,
      avg_purchase_price: purchase,
      suggested_unit_price: unit,
      selected_unit_price: unit,
      discount_percent: 0,
      reason: 'Base',
      source: 'BASE_PRICE',
      margin_amount: unit - purchase,
      margin_percent: 0,
    },
  }) as unknown as OutboundOrderItemSchema

const mountRow = (item: OutboundOrderItemSchema) =>
  mount(OutboundOrderItemRowCompact, {
    props: {
      item,
      currency: 'CZK',
      baseCurrency: 'CZK',
      exchangeRate: 1,
      orderCode: 'K1',
      readonly: true,
    },
    global: {
      stubs: {
        RouterLink: true,
        ProductAvailability: { template: '<i />' },
        OutboundOrderItemUpsertDialog: true,
        QPopupProxy: true,
      },
    },
  })

describe('OutboundOrderItemRowCompact remove', () => {
  const mountEditable = () =>
    mount(OutboundOrderItemRowCompact, {
      props: {
        item: makeItem(100, 60),
        currency: 'CZK',
        baseCurrency: 'CZK',
        exchangeRate: 1,
        orderCode: 'K1',
      },
      global: {
        stubs: {
          RouterLink: true,
          ProductAvailability: { template: '<i />' },
          OutboundOrderItemUpsertDialog: true,
          QPopupProxy: true,
          ConfirmDialog: true,
        },
      },
    })

  it('does not emit remove on delete click, opens confirmation instead', async () => {
    const wrapper = mountEditable()
    await wrapper.findComponent(CloseIconButton).find('button').trigger('click')
    expect(wrapper.emitted('remove')).toBeUndefined()
    expect(wrapper.findComponent(ConfirmDialog).props('show')).toBe(true)
  })

  it('emits remove only after confirmation', async () => {
    const wrapper = mountEditable()
    wrapper.findComponent(ConfirmDialog).vm.$emit('confirm')
    expect(wrapper.emitted('remove')).toHaveLength(1)
  })
})

describe('OutboundOrderItemRowCompact margin', () => {
  it('shows purchase price and green margin on gain', () => {
    const wrapper = mountRow(makeItem(100, 60))
    expect(wrapper.get('[data-test="item-purchase-price"]').text()).toContain('60.00')
    const margin = wrapper.get('[data-test="item-margin"]')
    expect(margin.text()).toContain('+80.00')
    expect(margin.text()).toContain('CZK')
    expect(margin.text()).not.toContain('66.7')
    expect(margin.text()).toContain('+40.0%')
    expect(margin.find('.text-green-600').exists()).toBe(true)
  })

  it('shows red margin on loss', () => {
    const wrapper = mountRow(makeItem(50, 80))
    const margin = wrapper.get('[data-test="item-margin"]')
    expect(margin.text()).toContain('-60.00')
    expect(margin.text()).toContain('-60.0%')
    expect(margin.find('.text-red').exists()).toBe(true)
  })

  it('shows highlighted unit price', () => {
    const text = mountRow(makeItem(100, 60)).get('[data-test="item-unit-price"]').text()
    expect(text).toContain('100.00')
    expect(text).toContain('CZK')
  })
})

describe('OutboundOrderItemRowCompact customer price indicator', () => {
  const withPricing = (source: string, unit: number, suggested: number) => {
    const item = makeItem(unit, 60)
    item.pricing_details = {
      ...item.pricing_details!,
      source,
      suggested_unit_price: suggested,
    } as typeof item.pricing_details
    return item
  }

  it.each([
    { source: 'CUSTOMER_OVERRIDE', unit: 100, suggested: 100, shown: true },
    { source: 'CUSTOMER_OVERRIDE', unit: 100, suggested: 100.005, shown: true },
    { source: 'CUSTOMER_OVERRIDE', unit: 90, suggested: 100, shown: false },
    { source: 'BASE_PRICE', unit: 100, suggested: 100, shown: false },
    { source: 'NO_DISCOUNT', unit: 100, suggested: 100, shown: false },
  ])('$source unit $unit suggested $suggested -> $shown', ({ source, unit, suggested, shown }) => {
    const wrapper = mountRow(withPricing(source, unit, suggested))

    expect(wrapper.find('[data-test="customer-price-indicator"]').exists()).toBe(shown)
  })
})

describe('OutboundOrderItemRowCompact foreign currency', () => {
  const foreignItem = () =>
    ({
      ...makeItem(50, 30),
      document_unit_price: 2,
      document_total_price: 4,
      kept_document_total_price: 4,
    }) as OutboundOrderItemSchema

  const mountForeign = () =>
    mount(OutboundOrderItemRowCompact, {
      props: {
        item: foreignItem(),
        currency: 'EUR',
        baseCurrency: 'CZK',
        exchangeRate: 25,
        orderCode: 'K1',
        readonly: true,
      },
      global: {
        stubs: {
          RouterLink: true,
          ProductAvailability: { template: '<i />' },
          OutboundOrderItemUpsertDialog: true,
          QPopupProxy: true,
        },
      },
    })

  it('shows selling price and total in the document currency, with the base amount hinted', () => {
    const wrapper = mountForeign()

    expect(wrapper.find('[data-test="item-unit-price"]').text()).toContain('2.00')
    expect(wrapper.find('[data-test="item-unit-price"]').text()).toContain('EUR')
    expect(wrapper.find('[data-test="item-unit-price-base"]').text()).toContain('50.00 CZK')
    expect(wrapper.find('[data-test="item-total-price-base"]').text()).toContain('100.00 CZK')
  })

  it('keeps purchase price and margin in the base currency', () => {
    const wrapper = mountForeign()

    expect(wrapper.find('[data-test="item-purchase-price"]').text()).toContain('30.00')
    expect(wrapper.find('[data-test="item-purchase-price"]').text()).toContain('CZK')
    expect(wrapper.find('[data-test="item-margin"]').text()).toContain('CZK')
  })

  it('has no base hints for a base currency document', () => {
    const wrapper = mountRow(makeItem(100, 60))

    expect(wrapper.find('[data-test="item-unit-price-base"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="item-total-price-base"]').exists()).toBe(false)
  })
})

describe('OutboundOrderItemRowCompact with returned goods', () => {
  // sold 10 x 100, 4 came back
  const partlyReturned = () =>
    ({
      ...makeItem(100, 60, 10),
      returned_amount: 4,
      kept_amount: 6,
      kept_total_price: 600,
      kept_document_total_price: 600,
    }) as OutboundOrderItemSchema

  it('shows the kept amount and total of a sold row, with the sold amount hinted', () => {
    const wrapper = mountRow(partlyReturned())

    expect(wrapper.get('[data-test="item-amount"]').text()).toBe('6')
    expect(wrapper.get('[data-test="item-sold-amount"]').text()).toContain('10')
    expect(wrapper.text()).toContain('600.00')
    expect(wrapper.text()).not.toContain('1000.00')
    // margin is computed from the kept part: 600 - 6 * 60
    expect(wrapper.get('[data-test="item-margin"]').text()).toContain('+240.00')
  })

  it('has no sold amount hint without a return', () => {
    const wrapper = mountRow(makeItem(100, 60, 10))

    expect(wrapper.find('[data-test="item-sold-amount"]').exists()).toBe(false)
    expect(wrapper.get('[data-test="item-amount"]').text()).toBe('10')
  })

  it('shows a returned row with its own amount and cost', () => {
    const wrapper = mountRow({
      ...makeItem(100, 60, 4),
      is_returned: true,
      kept_amount: 0,
      kept_total_price: 0,
      kept_document_total_price: 0,
    } as OutboundOrderItemSchema)

    expect(wrapper.get('[data-test="item-amount"]').text()).toBe('4')
    expect(wrapper.text()).toContain('-400.00')
  })

  it('shows a fully returned sold row as zero kept', () => {
    const wrapper = mountRow({
      ...makeItem(100, 60, 10),
      returned_amount: 10,
      kept_amount: 0,
      kept_total_price: 0,
      kept_document_total_price: 0,
    } as OutboundOrderItemSchema)

    expect(wrapper.get('[data-test="item-amount"]').text()).toBe('0')
    expect(wrapper.text()).toContain('0.00')
  })
})

describe('OutboundOrderItemRowCompact stock availability', () => {
  const mountKind = (kind: 'order' | 'calculation' | undefined, nonPhysical: boolean) => {
    const item = makeItem(100, 60)
    item.product.non_physical = nonPhysical
    return mount(
      {
        components: { Row: OutboundOrderItemRowCompact },
        props: ['item'],
        setup() {
          if (kind) provideOutboundDocumentKind(kind)
        },
        template:
          '<Row :item="item" currency="CZK" base-currency="CZK" :exchange-rate="1" order-code="K1" readonly />',
      },
      {
        props: { item },
        global: {
          stubs: {
            RouterLink: true,
            ProductAvailability: { template: '<i data-test="availability" />' },
            OutboundOrderItemUpsertDialog: true,
            QPopupProxy: true,
          },
        },
      },
    )
  }

  it.each([
    ['order', false, false, true],
    ['order', false, true, true],
    [undefined, false, false, true], // no provider -> order
    ['calculation', false, false, false],
    ['calculation', false, true, false],
    ['order', true, false, false],
    ['order', true, true, false],
  ] as const)(
    'kind=%s nonPhysical=%s cardLayout=%s -> chip shown=%s',
    (kind, nonPhysical, card, shown) => {
      cardLayout.current.value = card
      const wrapper = mountKind(kind, nonPhysical)
      expect(wrapper.find('[data-test="availability"]').exists()).toBe(shown)
      expect(wrapper.find('[data-test="order-item-card"]').exists()).toBe(card)
      cardLayout.current.value = false
    },
  )
})
