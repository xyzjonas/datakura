import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import OrderItemCard from '../OrderItemCard.vue'
import ItemMarginSummary from '../ItemMarginSummary.vue'

installQuasarPlugin()

const mocks = vi.hoisted(() => ({ admin: { value: false } }))

vi.mock('@/composables/use-auth', () => {
  const admin = ref(false)
  mocks.admin = admin
  return { isAdmin: admin }
})

const card = () =>
  mount(OrderItemCard, {
    props: {
      item: { index: 0, amount: 2, product: { code: 'A', name: 'A', unit: 'ks' } },
      currency: 'CZK',
      sellingPrice: 10,
      margin: { amount: 5, percent: 20, markupPercent: 25 },
    },
    global: { stubs: { RouterLink: { template: '<a><slot /></a>' } } },
  })

describe('cost visibility for non-admins', () => {
  it.each([
    [false, false],
    [true, true],
  ])('admin=%s -> purchase price and margin shown=%s', (admin, shown) => {
    mocks.admin.value = admin
    const wrapper = card()
    expect(wrapper.find('[data-test="item-purchase-price"]').exists()).toBe(shown)
    expect(wrapper.find('[data-test="item-margin"]').exists()).toBe(shown)
    // selling price stays visible, no crash on omitted total
    expect(wrapper.find('[data-test="item-unit-price"]').exists()).toBe(true)
  })

  it.each([
    [false, false],
    [true, true],
  ])('admin=%s -> margin summary shown=%s', (admin, shown) => {
    mocks.admin.value = admin
    const wrapper = mount(ItemMarginSummary, {
      props: { currency: 'CZK', amount: 1, purchasePrice: 5, totalPrice: 10 },
    })
    expect(wrapper.find('[data-test="item-margin-summary"]').exists()).toBe(shown)
  })
})
