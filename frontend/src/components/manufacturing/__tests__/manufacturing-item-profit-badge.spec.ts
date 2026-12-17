import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import ProfitBadge from '../ManufacturingItemProfitBadge.vue'

describe('ManufacturingItemProfitBadge', () => {
  it.each([[null], [undefined]])('is hidden without a price override (%s)', (profit) => {
    const wrapper = mount(ProfitBadge, { props: { profit } })
    expect(wrapper.find('span').exists()).toBe(false)
  })

  it.each([
    [150, 'item-profit', '+150'],
    [0, 'item-profit', '0'],
    [-20.5, 'item-loss', '-20,5'],
  ])('renders %s as %s', (profit, testId, text) => {
    const wrapper = mount(ProfitBadge, { props: { profit } })
    const badge = wrapper.find(`[data-test="${testId}"]`)
    expect(badge.exists()).toBe(true)
    expect(badge.text().replace(/\s/g, '').replace('−', '-')).toBe(text)
  })
})
