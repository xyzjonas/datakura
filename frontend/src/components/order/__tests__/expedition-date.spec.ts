import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import ExpeditionDate from '@/components/order/ExpeditionDate.vue'

describe('ExpeditionDate', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date(2026, 2, 16, 12, 0, 0))
  })
  afterEach(() => vi.useRealTimers())

  it('shows a dash without a date', () => {
    const wrapper = mount(ExpeditionDate, { props: { date: null } })

    expect(wrapper.text()).toBe('-')
    expect(wrapper.find('[data-test="expedition-date"]').exists()).toBe(false)
  })

  it('renders a past planned date red with the overdue label', () => {
    const wrapper = mount(ExpeditionDate, { props: { date: '2026-03-13' } })

    expect(wrapper.find('[data-test="expedition-date"]').classes()).toContain('text-negative')
    expect(wrapper.find('[data-test="expedition-date-overdue"]').text()).toBe('po termínu')
  })

  it.each(['2026-03-16', '2026-03-17'])('does not flag %s (today or later)', (date) => {
    const wrapper = mount(ExpeditionDate, { props: { date } })

    expect(wrapper.find('[data-test="expedition-date"]').classes()).not.toContain('text-negative')
    expect(wrapper.find('[data-test="expedition-date-overdue"]').exists()).toBe(false)
  })

  it('never flags a frozen (actual) date', () => {
    const wrapper = mount(ExpeditionDate, { props: { date: '2026-03-01', actual: true } })

    expect(wrapper.find('[data-test="expedition-date"]').classes()).not.toContain('text-negative')
    expect(wrapper.find('[data-test="expedition-date-overdue"]').exists()).toBe(false)
  })
})
