<template>
  <order-timeline :steps="steps" :step="step" :cancelled="step >= CANCELLED" />
</template>

<script setup lang="ts">
import { CANCELLED, INBOUND_ORDER_STATES } from '@/constants/inbound-order'
import { computed } from 'vue'
import OrderTimeline, { type TimelineStep } from '../OrderTimeline.vue'

const DRAFT_STEP: TimelineStep = {
  step: 1,
  title: 'Koncept',
  caption: 'Čeká na potvrzení',
  icon: 'sym_o_ink_pen',
}

const STEPS: TimelineStep[] = [
  {
    step: 2,
    title: 'Objednáno',
    caption: 'Zboží je na cestě',
    icon: 'sym_o_delivery_truck_speed',
  },
  { step: 3, title: 'Příjem', caption: 'Zboží čeká na příjem', icon: 'sym_o_fact_check' },
  {
    step: 4,
    title: 'Naskladnění',
    caption: 'Zboží je připraveno k naskladění',
    icon: 'sym_o_input',
  },
  { step: 5, title: 'Přijato', caption: 'Naskladněno', icon: 'warehouse' },
]

const props = defineProps<{ state: string }>()
const step = computed(() => INBOUND_ORDER_STATES[props.state]?.step ?? CANCELLED)

// draft: show "Koncept" and hide the putaway step; afterwards "Koncept" disappears
const steps = computed(() =>
  step.value < 2 ? [DRAFT_STEP, ...STEPS.filter((s) => s.step !== 4)] : STEPS,
)
</script>
