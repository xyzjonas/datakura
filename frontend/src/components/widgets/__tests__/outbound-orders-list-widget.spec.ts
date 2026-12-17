import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import {
  DEFAULT_ORDERS_LIST_CONFIG,
  normalizeOrdersListConfig,
  orderCell,
} from '../outbound-orders-list'
import { toIsoDate } from '@/utils/date'
import OutboundOrdersListWidget from '../OutboundOrdersListWidget.vue'

installQuasarPlugin()

const mocks = vi.hoisted(() => ({ getOrders: vi.fn() }))

vi.mock('@/client', () => ({
  warehouseApiRoutesOutboundOrdersGetOutboundOrders: mocks.getOrders,
}))

const order = (code: string, extra: object = {}) => ({
  code,
  state: 'NEW',
  created: '2026-06-02T10:00:00Z',
  customer: { name: `Customer ${code}` },
  external_code: null,
  expedition_date: null,
  ...extra,
})

const ok = (orders: object[]) => ({
  data: { data: orders, count: orders.length },
  response: { ok: true, statusText: 'OK' },
})

const mountWidget = () =>
  mount(OutboundOrdersListWidget, {
    global: {
      stubs: {
        'router-link': { props: ['to'], template: '<a :data-to="JSON.stringify(to)"><slot /></a>' },
        OutboundOrderStateBadge: { props: ['state'], template: '<span>{{ state }}</span>' },
        OutboundOrdersListSettings: true,
        QMenu: true,
      },
    },
  })

describe('OutboundOrdersListWidget', () => {
  beforeEach(() => {
    mocks.getOrders.mockReset()
    localStorage.clear()
  })

  it('loads newest orders with the default limit and links to all orders', async () => {
    mocks.getOrders.mockResolvedValue(ok([order('OP1'), order('OP2')]))
    const wrapper = mountWidget()
    await flushPromises()

    expect(mocks.getOrders).toHaveBeenCalledWith({
      query: { page: 1, page_size: DEFAULT_ORDERS_LIST_CONFIG.limit, ordering: '-created' },
    })
    expect(wrapper.findAll('[data-testid="order-row"]')).toHaveLength(2)
    expect(wrapper.get('[data-testid="all-orders-link"]').attributes('data-to')).toBe(
      JSON.stringify({ name: 'orders' }),
    )
  })

  it('renders only configured columns', async () => {
    localStorage.setItem(
      'dashboard-outbound-orders-list',
      JSON.stringify({ columns: ['code', 'customer'], limit: 5 }),
    )
    mocks.getOrders.mockResolvedValue(ok([order('OP1')]))
    const wrapper = mountWidget()
    await flushPromises()

    expect(mocks.getOrders.mock.calls[0]?.[0].query.page_size).toBe(5)
    expect(wrapper.findAll('th').map((th) => th.text())).toEqual(['Kód', 'Odběratel'])
  })

  it('shows empty state', async () => {
    mocks.getOrders.mockResolvedValue(ok([]))
    const wrapper = mountWidget()
    await flushPromises()
    expect(wrapper.find('[data-testid="empty-state"]').exists()).toBe(true)
  })

  it.each([
    [
      'http error',
      () => Promise.resolve({ data: undefined, response: { ok: false, statusText: 'Boom' } }),
    ],
    ['network failure', () => Promise.reject(new Error('Boom'))],
  ])('shows error state on %s', async (_name, result) => {
    mocks.getOrders.mockImplementation(result)
    const wrapper = mountWidget()
    await flushPromises()
    expect(wrapper.get('[data-testid="error-state"]').text()).toContain('Boom')
  })

  const daysFromToday = (days: number) => {
    const d = new Date()
    d.setDate(d.getDate() + days)
    return toIsoDate(d)
  }

  it.each([
    ['past date', () => daysFromToday(-3), false, true],
    ['today', () => daysFromToday(0), false, false],
    ['future date', () => daysFromToday(3), false, false],
    ['missing date', () => null, false, false],
    ['past date of fulfilled order', () => daysFromToday(-3), true, false],
  ])('expedition column: %s -> overdue=%s', async (_name, date, actual, overdue) => {
    localStorage.setItem(
      'dashboard-outbound-orders-list',
      JSON.stringify({ columns: ['code', 'expeditionDate'], limit: 5 }),
    )
    mocks.getOrders.mockResolvedValue(
      ok([order('OP1', { expedition_date: date(), expedition_date_actual: actual })]),
    )
    const wrapper = mountWidget()
    await flushPromises()

    expect(wrapper.find('[data-test="expedition-date-overdue"]').exists()).toBe(overdue)
    expect(wrapper.find('.text-negative').exists()).toBe(overdue)
  })

  it('table scrolls horizontally', async () => {
    mocks.getOrders.mockResolvedValue(ok([order('OP1')]))
    const wrapper = mountWidget()
    await flushPromises()
    expect(wrapper.get('[data-testid="orders-table"]').element.parentElement?.className).toContain(
      'overflow-auto',
    )
  })
})

describe('normalizeOrdersListConfig', () => {
  it.each([
    [null],
    [undefined],
    ['junk'],
    [{}],
    [{ columns: [], limit: 10 }],
    [{ columns: ['nope'], limit: 7 }],
    [{ columns: 'code', limit: '10' }],
  ])('falls back to defaults for %j', (raw) => {
    expect(normalizeOrdersListConfig(raw)).toEqual(DEFAULT_ORDERS_LIST_CONFIG)
  })

  it('keeps valid values, drops unknown columns and orders by catalogue', () => {
    expect(normalizeOrdersListConfig({ columns: ['created', 'x', 'code'], limit: 50 })).toEqual({
      columns: ['code', 'created'],
      limit: 50,
    })
  })
})

describe('orderCell', () => {
  it.each([
    [{}, 'externalCode', '-'],
    [{ external_code: 'E1' }, 'externalCode', 'E1'],
    [{}, 'expeditionDate', '-'],
    [{}, 'customer', 'Customer OP1'],
  ] as const)('%j / %s -> %s', (extra, key, expected) => {
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    expect(orderCell(order('OP1', extra) as any, key)).toBe(expected)
  })
})
