import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import OutboundOrderTimeline from '../OutboundOrderTimeline.vue'

installQuasarPlugin()

const circle = (w: ReturnType<typeof mount>, step: number) =>
  w.find(`[data-test="timeline-circle-${step}"]`)

describe('OutboundOrderTimeline', () => {
  it('does not render packing or shipping steps', () => {
    const wrapper = mount(OutboundOrderTimeline, { props: { order: { state: 'sent' } } })

    expect(wrapper.text()).toContain('Kompletace')
    expect(wrapper.text()).toContain('Odesláno')
    expect(wrapper.text()).not.toContain('Balení')
    expect(wrapper.text()).not.toContain('Expedice')
  })

  it('marks cancelled orders as failed', () => {
    const wrapper = mount(OutboundOrderTimeline, { props: { order: { state: 'cancelled' } } })

    expect(circle(wrapper, 2).classes()).toContain('bg-negative')
  })
})
