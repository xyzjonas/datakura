import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import OrderTimeline, { type TimelineStep } from '../OrderTimeline.vue'

const screen = vi.hoisted(() => ({ gt: { xs: true, sm: true, md: true } }))

vi.mock('quasar', async (importOriginal) => ({
  ...(await importOriginal<typeof import('quasar')>()),
  useQuasar: () => ({ screen }),
}))

installQuasarPlugin()

const STEPS: TimelineStep[] = [
  { step: 1, title: 'One', caption: 'c1', icon: 'i1' },
  { step: 2, title: 'Two', caption: 'c2', icon: 'i2' },
  { step: 3, title: 'Three', caption: 'c3', icon: 'i3' },
  { step: 4, title: 'Four', caption: 'c4', icon: 'i4' },
  { step: 50, title: 'Five', caption: 'c5', icon: 'i5' },
]

const setScreen = (size: 'xs' | 'sm' | 'md' | 'lg') => {
  screen.gt.xs = size !== 'xs'
  screen.gt.sm = size === 'md' || size === 'lg'
  screen.gt.md = size === 'lg'
}

const render = (step: number, cancelled = false, steps = STEPS) =>
  mount(OrderTimeline, { props: { steps, step, cancelled } })

const circle = (w: ReturnType<typeof render>, step: number) =>
  w.find(`[data-test="timeline-circle-${step}"]`)

describe('OrderTimeline', () => {
  beforeEach(() => setScreen('lg'))

  it.each([
    { step: 1, done: [], current: 1 },
    { step: 3, done: [1, 2], current: 3 },
    { step: 4, done: [1, 2, 3], current: 4 },
  ])('marks done/current/upcoming steps (step $step)', ({ step, done, current }) => {
    const w = render(step)
    for (const s of STEPS) {
      const classes = circle(w, s.step).classes()
      if (done.includes(s.step)) expect(classes).toContain('bg-positive')
      else if (s.step === current) expect(classes).toContain('bg-accent')
      else expect(classes).toContain('bg-gray-3')
    }
  })

  it('shows the final step as done once reached', () => {
    const w = render(50)
    expect(STEPS.every((s) => circle(w, s.step).classes().includes('bg-positive'))).toBe(true)
  })

  it.each([1, 3, 99])('shows red block icons up to the failed step when cancelled (%i)', (step) => {
    const w = render(step, true)
    for (const s of STEPS) {
      const failed = step >= s.step
      expect(circle(w, s.step).classes().includes('bg-negative')).toBe(failed)
      expect(circle(w, s.step).classes()).not.toContain('bg-positive')
      expect(circle(w, s.step).text()).toBe(failed ? 'block' : s.icon)
    }
    expect(w.findAll('.bg-negative').length).toBeGreaterThan(0)
  })

  it('renders title and caption of every step', () => {
    const w = render(2)
    for (const s of STEPS) {
      expect(w.text()).toContain(s.title)
      expect(w.text()).toContain(s.caption)
    }
  })

  it('shows nothing as done for an unknown step', () => {
    const w = render(7)
    expect(w.findAll('.bg-accent')).toHaveLength(0)
  })

  it.each([
    { size: 'lg', step: 3, visible: ['One', 'Two', 'Three', 'Four', 'Five'] },
    { size: 'md', step: 3, visible: ['One', 'Two', 'Three', 'Four', 'Five'] },
    { size: 'md', step: 1, visible: ['One', 'Two', 'Three'] },
    { size: 'sm', step: 3, visible: ['Two', 'Three', 'Four'] },
    { size: 'xs', step: 4, visible: ['Three', 'Four', 'Five'] },
    { size: 'xs', step: 1, visible: ['One', 'Two'] },
  ] as const)('hides distant steps on $size screen at step $step', ({ size, step, visible }) => {
    setScreen(size)
    const w = render(step)
    const shown = STEPS.map((s) => s.title).filter((t) => w.text().includes(t))
    expect(shown).toEqual(visible)
  })

  it('shows all steps on small screens when cancelled', () => {
    setScreen('xs')
    const w = render(99, true)
    expect(STEPS.every((s) => w.text().includes(s.title))).toBe(true)
  })
})
