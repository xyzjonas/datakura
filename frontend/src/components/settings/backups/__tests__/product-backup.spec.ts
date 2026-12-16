import { describe, expect, it } from 'vitest'

import {
  describeSchedule,
  formatSize,
  formatTime,
  parseTime,
  withFrequency,
} from '../product-backup'

const base = { enabled: true, frequency: 'daily', hour: 2, minute: 0 } as const

describe('formatTime / parseTime', () => {
  it.each([
    [0, 0, '00:00'],
    [2, 5, '02:05'],
    [23, 59, '23:59'],
  ])('formats %i:%i', (hour, minute, expected) => {
    expect(formatTime(hour, minute)).toBe(expected)
    expect(parseTime(expected)).toEqual({ hour, minute })
  })

  it.each([null, '', 'abc', '24:00', '12:60', '1:2'])('rejects %s', (value) => {
    expect(parseTime(value)).toBeNull()
  })
})

describe('describeSchedule', () => {
  it('describes a daily schedule', () => {
    expect(describeSchedule(base)).toBe('Denně v 02:00')
  })

  it.each([
    [1, 'Pondělí'],
    [0, 'Neděle'],
    [6, 'Sobota'],
  ])('describes a weekly schedule on weekday %i', (weekday, label) => {
    expect(describeSchedule({ ...base, frequency: 'weekly', weekday })).toBe(
      `Týdně: ${label} v 02:00`,
    )
  })

  it('describes a monthly schedule', () => {
    expect(describeSchedule({ ...base, frequency: 'monthly', day_of_month: 15, hour: 4 })).toBe(
      'Měsíčně: 15. den v 04:00',
    )
  })
})

describe('withFrequency', () => {
  it('fills the weekday and drops the day of month', () => {
    expect(withFrequency({ ...base, day_of_month: 9 }, 'weekly')).toMatchObject({
      frequency: 'weekly',
      weekday: 1,
      day_of_month: null,
    })
  })

  it('fills the day of month and drops the weekday', () => {
    expect(withFrequency({ ...base, weekday: 3 }, 'monthly')).toMatchObject({
      frequency: 'monthly',
      weekday: null,
      day_of_month: 1,
    })
  })

  it('keeps an already chosen day', () => {
    expect(withFrequency({ ...base, frequency: 'weekly', weekday: 5 }, 'weekly').weekday).toBe(5)
  })

  it('daily needs no day', () => {
    expect(withFrequency({ ...base, weekday: 3 }, 'daily')).toMatchObject({
      weekday: null,
      day_of_month: null,
    })
  })
})

describe('formatSize', () => {
  it.each([
    [0, '0 B'],
    [1023, '1023 B'],
    [1024, '1.0 kB'],
    [1536, '1.5 kB'],
    [1024 * 1024, '1.0 MB'],
  ])('%i bytes -> %s', (bytes, expected) => {
    expect(formatSize(bytes)).toBe(expected)
  })
})
