import { beforeEach, describe, expect, it, vi } from 'vitest'

import { DEFAULT_DASHBOARD_LAYOUT } from '@/components/widgets/dashboard-widgets'
import { useDashboardLayout } from '../use-dashboard-layout'

const sdk = vi.hoisted(() => ({
  getDashboardLayout: vi.fn(),
  saveDashboardLayout: vi.fn(),
  resetDashboardLayout: vi.fn(),
}))
vi.mock('@/client/sdk.gen', () => sdk)

const item = (key: string) => ({ key, x: 0, y: 0, w: 4, h: 2 })

describe('useDashboardLayout', () => {
  beforeEach(() => {
    vi.resetAllMocks()
  })

  it('starts with the default layout', () => {
    expect(useDashboardLayout().layout.value).toEqual(DEFAULT_DASHBOARD_LAYOUT)
  })

  it('falls back to the default layout when nothing is stored', async () => {
    sdk.getDashboardLayout.mockResolvedValue({ data: { data: { items: null } } })
    const { layout, load } = useDashboardLayout()

    await load()

    expect(layout.value).toEqual(DEFAULT_DASHBOARD_LAYOUT)
  })

  it('loads the stored layout and ignores unknown widget keys', async () => {
    sdk.getDashboardLayout.mockResolvedValue({
      data: { data: { items: [item('hero'), item('removedWidget')] } },
    })
    const { layout, load } = useDashboardLayout()

    await load()

    expect(layout.value).toEqual([item('hero')])
  })

  it('keeps an empty stored layout empty', async () => {
    sdk.getDashboardLayout.mockResolvedValue({ data: { data: { items: [] } } })
    const { layout, load } = useDashboardLayout()

    await load()

    expect(layout.value).toEqual([])
  })

  it('saves only known widgets and adopts the stored result', async () => {
    sdk.saveDashboardLayout.mockResolvedValue({ data: { data: { items: [item('hero')] } } })
    const { layout, save } = useDashboardLayout()

    const saved = await save([item('hero'), item('removedWidget')])

    expect(saved).toBe(true)
    expect(sdk.saveDashboardLayout).toHaveBeenCalledWith({ body: { items: [item('hero')] } })
    expect(layout.value).toEqual([item('hero')])
  })

  it('keeps the layout when saving fails', async () => {
    sdk.saveDashboardLayout.mockResolvedValue({ error: { detail: 'x' } })
    const { layout, save } = useDashboardLayout()

    expect(await save([item('hero')])).toBe(false)
    expect(layout.value).toEqual(DEFAULT_DASHBOARD_LAYOUT)
  })

  it('reset restores the default layout', async () => {
    sdk.saveDashboardLayout.mockResolvedValue({ data: { data: { items: [item('hero')] } } })
    sdk.resetDashboardLayout.mockResolvedValue({ data: { data: { items: null } } })
    const { layout, save, reset } = useDashboardLayout()
    await save([item('hero')])

    expect(await reset()).toBe(true)
    expect(layout.value).toEqual(DEFAULT_DASHBOARD_LAYOUT)
  })

  it('reset keeps the layout when the request fails', async () => {
    sdk.saveDashboardLayout.mockResolvedValue({ data: { data: { items: [item('hero')] } } })
    sdk.resetDashboardLayout.mockResolvedValue({ error: {} })
    const { layout, save, reset } = useDashboardLayout()
    await save([item('hero')])

    expect(await reset()).toBe(false)
    expect(layout.value).toEqual([item('hero')])
  })
})
