import { describe, expect, it } from 'vitest'

import {
  DASHBOARD_COLUMNS,
  DASHBOARD_WIDGETS,
  DEFAULT_DASHBOARD_LAYOUT,
  getDashboardWidget,
} from '../dashboard-widgets'

describe('dashboard widget catalogue', () => {
  it('has unique keys', () => {
    const keys = DASHBOARD_WIDGETS.map((w) => w.key)
    expect(new Set(keys).size).toBe(keys.length)
  })

  it.each(DASHBOARD_WIDGETS.map((w) => [w.key, w] as const))(
    'default size of %s fits the grid',
    (_key, widget) => {
      expect(widget.defaultSize.w).toBeGreaterThanOrEqual(1)
      expect(widget.defaultSize.w).toBeLessThanOrEqual(DASHBOARD_COLUMNS)
      expect(widget.defaultSize.h).toBeGreaterThanOrEqual(1)
    },
  )

  it('default layout only uses known widgets, each once, inside the grid', () => {
    const keys = DEFAULT_DASHBOARD_LAYOUT.map((i) => i.key)
    expect(new Set(keys).size).toBe(keys.length)
    for (const item of DEFAULT_DASHBOARD_LAYOUT) {
      expect(getDashboardWidget(item.key)).toBeDefined()
      expect(item.x + item.w).toBeLessThanOrEqual(DASHBOARD_COLUMNS)
    }
  })

  it('resolves unknown keys to undefined', () => {
    expect(getDashboardWidget('nope')).toBeUndefined()
  })
})
