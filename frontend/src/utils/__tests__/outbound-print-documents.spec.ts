import { describe, expect, it } from 'vitest'

import {
  OUTBOUND_CALCULATION_PRINT_DOCUMENTS,
  OUTBOUND_ORDER_PRINT_DOCUMENTS,
} from '@/utils/outbound-print-documents'

describe('OUTBOUND_ORDER_PRINT_DOCUMENTS', () => {
  it('offers the order and both conformity declarations', () => {
    expect(OUTBOUND_ORDER_PRINT_DOCUMENTS.map((d) => d.target)).toEqual([
      'outbound_order',
      'conformity_declaration_cs',
      'conformity_declaration_en',
    ])
  })

  it('has unique targets and non-empty labels', () => {
    const targets = OUTBOUND_ORDER_PRINT_DOCUMENTS.map((d) => d.target)
    expect(new Set(targets).size).toBe(targets.length)
    expect(OUTBOUND_ORDER_PRINT_DOCUMENTS.every((d) => d.label.length > 0)).toBe(true)
  })
})

describe('OUTBOUND_CALCULATION_PRINT_DOCUMENTS', () => {
  it('offers only the offer template', () => {
    expect(OUTBOUND_CALCULATION_PRINT_DOCUMENTS.map((d) => d.target)).toEqual(['offer'])
    expect(OUTBOUND_ORDER_PRINT_DOCUMENTS.map((d) => d.target)).not.toContain('offer')
  })
})
