<template>
  <foreground-panel>
    <template #header>
      <span class="uppercase text-xs text-muted">Stav objednávky</span>
    </template>
    <order-timeline :steps="STEPS" :step="step" :cancelled="step >= CANCELLED" />
  </foreground-panel>
</template>

<script setup lang="ts">
import type { OutboundOrderSchema } from '@/client'
import { CANCELLED, OUTBOUND_ORDER_STATES } from '@/constants/outbound-order'
import { computed } from 'vue'
import ForegroundPanel from '../ForegroundPanel.vue'
import OrderTimeline, { type TimelineStep } from '../OrderTimeline.vue'

const STEPS: TimelineStep[] = [
  {
    step: 2,
    title: 'Potvrzeno',
    caption: 'Objednávka potvrzena',
    icon: 'sym_o_approval_delegation',
  },
  { step: 3, title: 'Kompletace', caption: 'Zboží se kompletuje', icon: 'sym_o_handyman' },
  { step: 4, title: 'Odesláno', caption: 'Výdejka dokončena', icon: 'sym_o_send' },
  { step: 5, title: 'Vyfakturováno', caption: 'Faktura vystavena', icon: 'sym_o_receipt_long' },
  {
    step: 6,
    title: 'Čeká na úhradu',
    caption: 'Po splatnosti bez úhrady',
    icon: 'sym_o_hourglass_top',
  },
  {
    step: 7,
    title: 'Dokončeno / uhrazeno',
    caption: 'Objednávka uzavřena',
    icon: 'sym_o_check_circle',
  },
]

const props = defineProps<{ order: Pick<OutboundOrderSchema, 'state'> }>()

const step = computed(() => OUTBOUND_ORDER_STATES[props.order.state]?.step ?? CANCELLED)
</script>
