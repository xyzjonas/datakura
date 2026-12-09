import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import { INBOUND_ORDER_STATES } from '@/constants/inbound-order'
import InboundOrderTimeline from '../InboundOrderTimeline.vue'

installQuasarPlugin()

const circle = (w: ReturnType<typeof mount>, step: number) =>
  w.find(`[data-test="timeline-circle-${step}"]`)

describe('InboundOrderTimeline', () => {
  it.each(Object.entries(INBOUND_ORDER_STATES).filter(([, s]) => s.step < 99))(
    'maps state %s to the right current step',
    (state, cfg) => {
      const w = mount(InboundOrderTimeline, { props: { state } })
      if (cfg.step === 5) expect(circle(w, 5).classes()).toContain('bg-positive')
      else expect(circle(w, cfg.step).classes()).toContain('bg-accent')
    },
  )

  it.each([
    { state: 'draft', draft: true },
    { state: 'cancelled', draft: false },
    { state: 'unknown-state', draft: false },
  ])('shows the Koncept step only before confirmation ($state)', ({ state, draft }) => {
    const w = mount(InboundOrderTimeline, { props: { state } })
    expect(w.text().includes('Koncept')).toBe(draft)
  })

  it('treats unknown states as cancelled', () => {
    const w = mount(InboundOrderTimeline, { props: { state: 'nonsense' } })
    expect(circle(w, 2).classes()).toContain('bg-negative')
  })
})
