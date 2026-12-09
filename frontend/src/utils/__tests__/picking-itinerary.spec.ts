import { describe, expect, it } from 'vitest'
import {
  hideUnavailableRows,
  sortItinerary,
  unavailableRows,
} from '../picking-itinerary'

const row = (id: number, index: number, location?: string, unavailable = false) =>
  ({
    id,
    index,
    unavailable,
    suggested_item: location ? { location: { code: location } } : null,
    warehouse_item: null,
  }) as never

describe('sortItinerary', () => {
  it.each([
    { sort: 'line' as const, expected: [2, 1, 3, 4] },
    { sort: 'location' as const, expected: [3, 1, 2, 4] },
  ])('sorts by $sort', ({ sort, expected }) => {
    // line order: 2 (idx 0), 1 (idx 1), 3 (idx 2), 4 (idx 3)
    const rows = [row(1, 1, 'B-2'), row(2, 0), row(3, 2, 'A-1'), row(4, 3)]
    expect(sortItinerary(rows, sort).map((r: { id: number }) => r.id)).toEqual(expected)
  })

  it('is stable by line index for equal locations and keeps location-less rows last', () => {
    const rows = [row(1, 3, 'A'), row(2, 1, 'A'), row(3, 0), row(4, 2, 'A')]
    expect(sortItinerary(rows, 'location').map((r: { id: number }) => r.id)).toEqual([2, 4, 1, 3])
  })

  it('compares location codes numerically and does not mutate the input', () => {
    const rows = [row(1, 0, 'R10'), row(2, 1, 'R2')]
    expect(sortItinerary(rows, 'location').map((r: { id: number }) => r.id)).toEqual([2, 1])
    expect(rows.map((r: { id: number }) => r.id)).toEqual([1, 2])
  })

  it('handles an empty list', () => {
    expect(sortItinerary([], 'location')).toEqual([])
  })
})

describe('unavailable filters', () => {
  const rows = [row(1, 0), row(2, 1, undefined, true), row(3, 2, undefined, true)]
  it('selects unavailable rows', () => {
    expect(unavailableRows(rows).map((r: { id: number }) => r.id)).toEqual([2, 3])
  })
  it('hides unavailable rows', () => {
    expect(hideUnavailableRows(rows).map((r: { id: number }) => r.id)).toEqual([1])
  })
})
