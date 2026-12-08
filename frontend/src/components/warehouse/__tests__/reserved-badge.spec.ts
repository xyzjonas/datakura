import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import ReservedBadge from '../ReservedBadge.vue'

installQuasarPlugin()

const mountIt = (item: Record<string, unknown>) =>
  mount(ReservedBadge, { props: { item: { unit_of_measure: 'ks', ...item } as never } })

describe('ReservedBadge', () => {
  it.each([
    { amount: 10, reserved_amount: 0, free_amount: 10 },
    { amount: 10, reserved_amount: undefined, free_amount: undefined },
  ])('renders nothing without a reservation (%o)', (item) => {
    expect(mountIt(item).find('[data-test="reserved-badge"]').exists()).toBe(false)
  })

  it.each([
    { amount: 10, reserved_amount: 10, free_amount: 0, label: 'REZERVOVÁNO', free: 'volné: 0 ks' },
    {
      amount: 10,
      reserved_amount: 4,
      free_amount: 6,
      label: 'ČÁSTEČNĚ REZERVOVÁNO',
      free: 'volné: 6 ks',
    },
    // free amount missing in the payload: derived from amount - reserved
    {
      amount: 10,
      reserved_amount: 3,
      free_amount: undefined,
      label: 'ČÁSTEČNĚ REZERVOVÁNO',
      free: 'volné: 7 ks',
    },
  ])('shows "$label" with remaining amount', ({ label, free, ...item }) => {
    const wrapper = mountIt(item)

    expect(wrapper.find('[data-test="reserved-label"]').text()).toBe(label)
    expect(wrapper.find('[data-test="reserved-free"]').text()).toBe(free)
  })
})
