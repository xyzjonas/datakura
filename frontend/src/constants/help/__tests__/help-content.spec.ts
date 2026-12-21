import { describe, expect, it } from 'vitest'
import { HELP_FLOWS } from '@/constants/help'
import { SETTINGS_TABS } from '@/constants/settings-tabs'

describe.each(HELP_FLOWS.map((f) => [f.id, f] as const))('help flow %s', (_id, flow) => {
  it('has a label, summary and steps', () => {
    expect(flow.label.trim()).not.toBe('')
    expect(flow.summary.trim()).not.toBe('')
    expect(flow.steps.length).toBeGreaterThan(0)
  })

  it('has steps with a title and description and unique ids', () => {
    const ids = flow.steps.map((s) => s.id)
    expect(new Set(ids).size).toBe(ids.length)
    for (const step of flow.steps) {
      expect(step.title.trim()).not.toBe('')
      expect(step.description.trim()).not.toBe('')
    }
  })

  it('links only to existing Settings tabs', () => {
    const tabs = flow.steps.flatMap((s) => s.settings ?? []).map((s) => s.settingsTab)
    for (const tab of tabs) {
      if (tab) expect(SETTINGS_TABS).toContain(tab)
    }
  })
})

it('has unique flow ids', () => {
  const ids = HELP_FLOWS.map((f) => f.id)
  expect(new Set(ids).size).toBe(ids.length)
})
