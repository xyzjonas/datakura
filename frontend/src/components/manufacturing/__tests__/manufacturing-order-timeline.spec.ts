import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import { MANUFACTURING_ORDER_STATES } from '@/constants/manufacturing-order'
import ManufacturingOrderTimeline from '../ManufacturingOrderTimeline.vue'

installQuasarPlugin()

const circle = (w: ReturnType<typeof mount>, step: number) =>
  w.find(`[data-test="timeline-circle-${step}"]`)

describe('ManufacturingOrderTimeline', () => {
  it.each(Object.entries(MANUFACTURING_ORDER_STATES).filter(([, s]) => s.step < 99))(
    'maps state %s to the right step',
    (state, cfg) => {
      const w = mount(ManufacturingOrderTimeline, { props: { state } })
      const expected = cfg.step === 4 ? 'bg-positive' : 'bg-accent'
      expect(circle(w, cfg.step).classes()).toContain(expected)
    },
  )

  it.each(['cancelled', 'unknown'])('marks %s as failed', (state) => {
    const w = mount(ManufacturingOrderTimeline, { props: { state } })
    expect(circle(w, 1).classes()).toContain('bg-negative')
    expect(circle(w, 4).classes()).toContain('bg-negative')
  })
})
