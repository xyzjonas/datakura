import { nextTick } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('@/components/widgets/dashboard-widgets', () => {
  const widgets = ['a', 'b', 'c'].map((key) => ({ key, label: key, component: {} }))
  return { DASHBOARD_WIDGETS: widgets, DASHBOARD_WIDGET_KEYS: widgets.map((w) => w.key) }
})

import { useDashboardLayout } from '../use-dashboard-layout'

const STORAGE_KEY = 'app-setting-dashboard-layout'

describe('useDashboardLayout', () => {
  beforeEach(() => {
    useDashboardLayout().reset()
  })

  it('shows every widget in 3 columns by default', () => {
    const { widgetKeys, columns } = useDashboardLayout()

    expect(widgetKeys.value).toEqual(['a', 'b', 'c'])
    expect(columns.value).toBe(3)
  })

  it('persists the selection and keeps catalogue order', async () => {
    const { widgetKeys, widgets } = useDashboardLayout()

    widgetKeys.value = ['c', 'a']
    await nextTick()

    expect(widgetKeys.value).toEqual(['a', 'c'])
    expect(widgets.value.map((w) => w.key)).toEqual(['a', 'c'])
    expect(JSON.parse(localStorage.getItem(STORAGE_KEY)!).widgets).toEqual(['c', 'a'])
  })

  it('allows an empty selection', () => {
    const { widgetKeys, widgets } = useDashboardLayout()

    widgetKeys.value = []

    expect(widgets.value).toEqual([])
  })

  it('ignores unknown stored widget keys', () => {
    const { widgetKeys } = useDashboardLayout()

    widgetKeys.value = ['gone', 'b', 'b']

    expect(widgetKeys.value).toEqual(['b'])
  })

  it.each([
    [0, 1],
    [-3, 1],
    [1, 1],
    [2.4, 2],
    [4, 4],
    [9, 4],
    [Number.NaN, 3],
  ])('clamps %s columns to %s', (input, expected) => {
    const { columns } = useDashboardLayout()

    columns.value = input

    expect(columns.value).toBe(expected)
  })

  it('survives a corrupted stored value', async () => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({ widgets: 'nope', columns: 'x' }))
    // re-read through the shared ref
    const { widgetKeys, columns, reset } = useDashboardLayout()
    reset()
    await nextTick()
    localStorage.setItem(STORAGE_KEY, JSON.stringify({ widgets: 'nope', columns: 'x' }))
    window.dispatchEvent(new StorageEvent('storage', { key: STORAGE_KEY }))
    await nextTick()

    expect(widgetKeys.value.every((key) => ['a', 'b', 'c'].includes(key))).toBe(true)
    expect(columns.value).toBeGreaterThanOrEqual(1)
    expect(columns.value).toBeLessThanOrEqual(4)
  })

  it('reset restores the defaults', () => {
    const { widgetKeys, columns, reset } = useDashboardLayout()
    widgetKeys.value = ['a']
    columns.value = 1

    reset()

    expect(widgetKeys.value).toEqual(['a', 'b', 'c'])
    expect(columns.value).toBe(3)
  })
})
