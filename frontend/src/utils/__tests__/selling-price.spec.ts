import { describe, expect, it } from 'vitest'
import { suggestSellingPrice } from '../selling-price'

describe('suggestSellingPrice', () => {
  it.each([
    [100, 1.25, 125],
    [130, 1.25, 162.5],
    [100.01, 1.3333, 133.34],
    [10, 1, 10],
    [10, 0.9, 9],
    [0.01, 1.5, 0.02],
  ])('%d * %d = %d', (purchase, coefficient, expected) => {
    expect(suggestSellingPrice(purchase, coefficient)).toBe(expected)
  })

  it.each([
    [100, 0],
    [100, -1.2],
    [100, null],
    [100, undefined],
    [0, 1.25],
    [-5, 1.25],
    [Number.NaN, 1.25],
  ])('nothing to suggest for purchase %d, coefficient %s', (purchase, coefficient) => {
    expect(suggestSellingPrice(purchase, coefficient)).toBeNull()
  })
})
