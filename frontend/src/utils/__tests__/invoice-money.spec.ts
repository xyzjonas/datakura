import { describe, expect, it } from 'vitest'
import { formatCents, rowTotalCents, sumCents, toAmount, toCents } from '../invoice-money'

describe('toCents', () => {
  it.each([
    [0.004, 0],
    [0.005, 1],
    [0.015, 2],
    [2.675, 268], // 2.675 * 100 === 267.49999999999994
    [1.005, 101],
    [-0.005, -1],
    [100, 10000],
    [0, 0],
  ])('rounds %s half up to %s cents', (value, cents) => {
    expect(toCents(value)).toBe(cents)
  })
})

describe('rowTotalCents', () => {
  it.each([
    [3, 0.335, 102], // unit price rounded to 0.34 first
    [0.3333, 10, 333],
    [1, 0, 0],
    [7, 19.99, 13993],
    [1000, 0.01, 1000],
  ])('%s x %s = %s cents', (amount, unit, cents) => {
    expect(rowTotalCents(amount, unit)).toBe(cents)
  })
})

describe('sumCents', () => {
  it('sums the rounded rows exactly and subtracts returned ones', () => {
    expect(
      sumCents([
        { total_price: 10.01 },
        { total_price: 0.02, is_returned: true },
        { total_price: 5.55 },
      ]),
    ).toBe(1554)
  })

  it('does not drift where a float sum would', () => {
    const rows = Array.from({ length: 10 }, () => ({ total_price: 0.1 }))
    expect(rows.reduce((s, r) => s + r.total_price, 0)).not.toBe(1) // 0.9999999999999999
    expect(formatCents(sumCents(rows))).toBe('1.00')
  })

  it('is zero for no rows', () => {
    expect(sumCents([])).toBe(0)
  })
})

describe('toAmount', () => {
  it('keeps 4 decimal places', () => {
    expect(toAmount(1.23456)).toBe(1.2346)
    expect(toAmount(3)).toBe(3)
  })
})
