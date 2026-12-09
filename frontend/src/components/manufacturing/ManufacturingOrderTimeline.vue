<template>
  <order-timeline :steps="STEPS" :step="step" :cancelled="step >= CANCELLED" />
</template>

<script setup lang="ts">
import { CANCELLED, MANUFACTURING_ORDER_STATES } from '@/constants/manufacturing-order'
import { computed } from 'vue'
import OrderTimeline, { type TimelineStep } from '../OrderTimeline.vue'

const STEPS: TimelineStep[] = [
  { step: 1, title: 'Koncept', caption: 'Čeká na potvrzení', icon: 'sym_o_ink_pen' },
  {
    step: 2,
    title: 'Potvrzeno',
    caption: 'Zboží čeká na výdej na pracoviště',
    icon: 'sym_o_order_approve',
  },
  {
    step: 3,
    title: 'Zpracovává se',
    caption: 'Zboží je na pracovišti',
    icon: 'sym_o_manufacturing',
  },
  { step: 4, title: 'Dokončeno', caption: 'Výroba dokončena', icon: 'sym_o_check_circle' },
]

const props = defineProps<{ state: string }>()
const step = computed(() => MANUFACTURING_ORDER_STATES[props.state]?.step ?? CANCELLED)
</script>
