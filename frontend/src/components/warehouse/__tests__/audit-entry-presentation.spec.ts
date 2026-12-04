import { describe, expect, it } from 'vitest'

import {
  getAuditEntryColor,
  getAuditEntryIcon,
  isAuditError,
} from '../audit-entry-presentation'

describe('audit entry presentation', () => {
  it.each([
    ['create', 'positive', 'add'],
    ['update', 'grey-7', 'edit'],
    ['delete', 'negative', 'delete'],
    ['transition', 'warning', 'sym_o_double_arrow'],
    ['other', 'grey-7', 'history'],
    ['error', 'negative', 'error_outline'],
    [' ERROR ', 'negative', 'error_outline'],
    ['unknown', 'grey-7', 'history'],
    [null, 'grey-7', 'history'],
    [undefined, 'grey-7', 'history'],
  ])('action %j -> %s / %s', (action, color, icon) => {
    const entry = { source: 'audit', action }
    expect(getAuditEntryColor(entry)).toBe(color)
    expect(getAuditEntryIcon(entry)).toBe(icon)
  })

  it('movement source wins over action', () => {
    const entry = { source: 'movement', action: 'error' }
    expect(getAuditEntryColor(entry)).toBe('primary')
    expect(getAuditEntryIcon(entry)).toBe('swap_horiz')
  })

  it.each([
    ['error', true],
    ['ERROR', true],
    ['other', false],
    [null, false],
    [undefined, false],
  ])('isAuditError(%j) = %s', (action, expected) => {
    expect(isAuditError(action)).toBe(expected)
  })
})
