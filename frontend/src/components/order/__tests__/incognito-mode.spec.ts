import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { OutboundOrderItemSchema } from '@/client'
import { useAppSettings } from '@/composables/use-app-settings'
import { setMinimumMarkupPercent } from '@/composables/use-minimum-profit'
import { calculateMargin } from '@/utils/margin'
import IncognitoToggleButton from '../../layout/IncognitoToggleButton.vue'
import BelowMinimumProfitBadge from '../BelowMinimumProfitBadge.vue'
import ItemMarginSummary from '../ItemMarginSummary.vue'
import MarginPercent from '../MarginPercent.vue'
import MarginText from '../MarginText.vue'
import MinimumProfitBanner from '../MinimumProfitBanner.vue'
import OrderTotalsHeader from '../OrderTotalsHeader.vue'
import OutboundOrderItemRowCompact from '../OutboundOrderItemRowCompact.vue'
import OutboundOrderProductsList from '../OutboundOrderProductsList.vue'

// the item rows show a stock chip that would hit the API
vi.mock('@/components/product/ProductAvailability.vue', () => ({
  default: { template: '<i data-test="availability" />' },
}))

installQuasarPlugin()

const { incognitoMode } = useAppSettings()

afterEach(() => {
  incognitoMode.value = false
  setMinimumMarkupPercent(0)
  localStorage.clear()
})

const margin = calculateMargin(140, 100)

const item = {
  index: 0,
  amount: 1,
  unit_price: 110,
  total_price: 110,
  document_unit_price: 110,
  document_total_price: 110,
  product: { code: 'P1', name: 'Prod', unit: 'KS', base_price: 110, purchase_price: 100 },
  pricing_details: { avg_purchase_price: 100 },
} as unknown as OutboundOrderItemSchema

const mounters: Record<string, () => ReturnType<typeof mount>> = {
  MarginPercent: () => mount(MarginPercent, { props: { margin } }),
  MarginPercentMarkup: () => mount(MarginPercent, { props: { margin, markup: true } }),
  MarginText: () => mount(MarginText, { props: { margin, currency: 'CZK' } }),
  ItemMarginSummary: () =>
    mount(ItemMarginSummary, {
      props: { currency: 'CZK', amount: 1, purchasePrice: 100, totalPrice: 140 },
    }),
  OrderTotalsHeader: () =>
    mount(OrderTotalsHeader, {
      props: {
        order: {
          currency: 'CZK',
          document_currency: 'CZK',
          exchange_rate: 1,
          items: [item],
        } as never,
      },
    }),
  OutboundOrderItemRowCompact: () =>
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
          ProductAvailability: true,
          OutboundOrderItemUpsertDialog: true,
          QPopupProxy: true,
        },
      },
    }),
}

const MARGIN_LABELS = ['Marže', 'Přirážka', 'Zisk']

describe('incognito mode', () => {
  it.each(Object.keys(mounters))('%s shows margin figures when off', (name) => {
    const text = mounters[name]!().text()
    expect(text).toMatch(/%|CZK/)
  })

  it.each(['MarginPercent', 'MarginPercentMarkup', 'MarginText'])(
    '%s renders an empty element when on',
    (name) => {
      incognitoMode.value = true
      const wrapper = mounters[name]!()
      expect(wrapper.text()).toBe('')
      expect(wrapper.html()).not.toContain('text-green')
      expect(wrapper.html()).not.toContain('text-red')
    },
  )

  it.each(['ItemMarginSummary', 'OrderTotalsHeader'])(
    '%s hides margin labels and values when on',
    (name) => {
      incognitoMode.value = true
      const wrapper = mounters[name]!()
      for (const label of MARGIN_LABELS) expect(wrapper.text()).not.toContain(label)
      expect(wrapper.text()).not.toContain('%')
      expect(wrapper.html()).not.toContain('text-green')
    },
  )

  it('OrderTotalsHeader keeps the price and weight tiles', () => {
    incognitoMode.value = true
    const wrapper = mounters.OrderTotalsHeader!()
    expect(wrapper.find('[data-test="order-total-price"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('Hmotnost')
    for (const id of ['order-margin-percent', 'order-markup-percent', 'order-profit'])
      expect(wrapper.find(`[data-test="${id}"]`).exists()).toBe(false)
  })

  it('item row hides margin and the below-minimum badge but keeps the total', () => {
    setMinimumMarkupPercent(30)
    incognitoMode.value = true
    const wrapper = mounters.OutboundOrderItemRowCompact!()
    expect(wrapper.get('[data-test="item-margin"]').text()).toBe('')
    expect(wrapper.find('[data-test="below-minimum-profit"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('110')
  })

  it.each([
    ['visible when off', false, true],
    ['hidden when on', true, false],
  ])('minimum profit banner: %s', (_, incognito, visible) => {
    incognitoMode.value = incognito
    const wrapper = mount(MinimumProfitBanner, {
      props: { itemCount: 1, orderBelow: true, minimumMarkupPercent: 25, documentLabel: 'nabídky' },
    })
    expect(wrapper.find('[data-test="minimum-profit-banner"]').exists()).toBe(visible)
  })

  it.each([
    [false, true],
    [true, false],
  ])('below-minimum badge with incognito=%s -> visible=%s', (incognito, visible) => {
    incognitoMode.value = incognito
    expect(mount(BelowMinimumProfitBadge).find('[data-test="below-minimum-profit"]').exists()).toBe(
      visible,
    )
  })

  it.each([
    ['shown when off', false, true],
    ['hidden when on', true, false],
  ])('outbound items list purchase price header: %s', (_, incognito, visible) => {
    incognitoMode.value = incognito
    const wrapper = mount(OutboundOrderProductsList, {
      props: {
        items: [item],
        currency: 'CZK',
        baseCurrency: 'CZK',
        exchangeRate: 1,
        orderCode: 'K1',
        readonly: true,
      },
      global: {
        stubs: {
          RouterLink: true,
          ProductAvailability: true,
          OutboundOrderItemUpsertDialog: true,
          QPopupProxy: true,
        },
      },
    })
    expect(wrapper.text().includes('Nákupní cena')).toBe(visible)
    expect(wrapper.text()).toContain('Prodejní cena')
    expect(wrapper.text()).toContain('Marže')
    expect(wrapper.find('[data-test="item-purchase-price"]').exists()).toBe(true)
  })

  it('toggle button flips the flag back and forth and persists it', async () => {
    const wrapper = mount(IncognitoToggleButton)
    await wrapper.get('[data-test="incognito-toggle"]').trigger('click')
    expect(incognitoMode.value).toBe(true)
    expect(localStorage.getItem('app-setting-incognito-mode')).toBe('true')
    await wrapper.get('[data-test="incognito-toggle"]').trigger('click')
    expect(incognitoMode.value).toBe(false)
    expect(localStorage.getItem('app-setting-incognito-mode')).toBe('false')
  })
})
