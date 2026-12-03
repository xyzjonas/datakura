import { describe, expect, it } from 'vitest'
import { currentMonthRange, toIsoDate } from '../date'

describe('currentMonthRange', () => {
  it.each([
    ['mid month', new Date(2026, 2, 15), '2026-03-01', '2026-03-31'],
    ['first day', new Date(2026, 3, 1), '2026-04-01', '2026-04-30'],
    ['last day of year', new Date(2026, 11, 31, 23, 59), '2026-12-01', '2026-12-31'],
    ['first day of year', new Date(2027, 0, 1), '2027-01-01', '2027-01-31'],
    ['leap february', new Date(2028, 1, 10), '2028-02-01', '2028-02-29'],
    ['normal february', new Date(2027, 1, 10), '2027-02-01', '2027-02-28'],
  ])('%s', (_name, now, from, to) => {
    expect(currentMonthRange(now)).toEqual({ from, to })
  })
})

describe('toIsoDate', () => {
  it('pads and uses the local date', () => {
    expect(toIsoDate(new Date(2026, 0, 5, 0, 30))).toBe('2026-01-05')
  })
})
