import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import MonthlyProfitWidget from '../MonthlyProfitWidget.vue'
import MonthlyTurnoverWidget from '../MonthlyTurnoverWidget.vue'

installQuasarPlugin()

const mocks = vi.hoisted(() => ({
  getTurnover: vi.fn(),
  getProfit: vi.fn(),
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesAnalyticsGetMonthlyTurnover: mocks.getTurnover,
  warehouseApiRoutesAnalyticsGetMonthlyProfit: mocks.getProfit,
}))

vi.mock('vue-chrts', () => ({
  AreaChart: {
    props: ['data', 'categories'],
    template: '<div data-testid="chart" :data-points="data.length" />',
  },
}))

const metric = {
  currency: 'CZK',
  current: '1234.50',
  previous: '99.00',
  series: [
    { month: '2026-11-01', value: '99.00' },
    { month: '2026-12-01', value: '1234.50' },
  ],
}

const ok = (data: unknown) => ({ data: { data }, response: { ok: true, statusText: 'OK' } })

const normalize = (text: string) => text.replace(/\s/g, ' ')

describe.each([
  ['MonthlyTurnoverWidget', MonthlyTurnoverWidget, () => mocks.getTurnover, 'Měsíční obrat'],
  ['MonthlyProfitWidget', MonthlyProfitWidget, () => mocks.getProfit, 'Měsíční zisk'],
])('%s', (_name, component, getMock, title) => {
  beforeEach(() => {
    mocks.getTurnover.mockReset()
    mocks.getProfit.mockReset()
  })

  it('shows the current month, the previous month and a trend chart', async () => {
    getMock().mockResolvedValue(ok(metric))

    const wrapper = mount(component)
    await flushPromises()

    expect(wrapper.text()).toContain(title)
    expect(normalize(wrapper.get('[data-testid="monthly-current"]').text())).toContain('1 234,50')
    expect(normalize(wrapper.get('[data-testid="monthly-previous"]').text())).toContain(
      'Minulý měsíc: 99,00',
    )
    expect(wrapper.get('[data-testid="chart"]').attributes('data-points')).toBe('2')
  })

  it('renders negative values (loss)', async () => {
    getMock().mockResolvedValue(ok({ ...metric, current: '-50.00' }))

    const wrapper = mount(component)
    await flushPromises()

    expect(normalize(wrapper.get('[data-testid="monthly-current"]').text())).toContain('-50,00')
  })

  it('shows an error when the API answers with a failure', async () => {
    getMock().mockResolvedValue({
      data: undefined,
      response: { ok: false, statusText: 'Server error' },
    })

    const wrapper = mount(component)
    await flushPromises()

    expect(wrapper.text()).toContain('Nepodařilo se načíst')
    expect(wrapper.text()).toContain('Server error')
    expect(wrapper.get('[data-testid="monthly-current"]').text()).toBe('—')
  })

  it('shows an error when the request throws', async () => {
    getMock().mockRejectedValue(new Error('offline'))

    const wrapper = mount(component)
    await flushPromises()

    expect(wrapper.text()).toContain('offline')
  })
})
