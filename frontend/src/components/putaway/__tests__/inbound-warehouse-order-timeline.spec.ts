import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import type { InboundWarehouseOrderSchema } from '@/client'
import InboundWarehouseOrderTimeline from '../InboundWarehouseOrderTimeline.vue'

installQuasarPlugin()

const render = (state: string) =>
  mount(InboundWarehouseOrderTimeline, {
    props: { order: { state } as InboundWarehouseOrderSchema },
  })
const circle = (w: ReturnType<typeof render>, step: number) =>
  w.find(`[data-test="timeline-circle-${step}"]`)

describe('InboundWarehouseOrderTimeline', () => {
  it.each([
    { state: 'in transit', step: 0, cls: 'bg-accent' },
    { state: 'pending', step: 2, cls: 'bg-accent' },
    { state: 'started', step: 3, cls: 'bg-accent' },
    { state: 'completed', step: 4, cls: 'bg-positive' },
  ])('state $state -> step $step is $cls', ({ state, step, cls }) => {
    expect(circle(render(state), step).classes()).toContain(cls)
  })

  it.each(['cancelled', 'unknown'])('marks %s as failed', (state) => {
    const w = render(state)
    expect(circle(w, 0).classes()).toContain('bg-negative')
    expect(circle(w, 4).classes()).toContain('bg-negative')
  })
})
