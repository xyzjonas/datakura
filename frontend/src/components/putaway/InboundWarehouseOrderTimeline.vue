<template>
  <order-timeline :steps="STEPS" :step="step" :cancelled="step >= CANCELLED" />
</template>

<script setup lang="ts">
import type { InboundWarehouseOrderSchema } from '@/client'
import { CANCELLED, getInboundWarehouseOrderStep } from '@/constants/inbound-warehouse-order'
import { computed } from 'vue'
import OrderTimeline, { type TimelineStep } from '../OrderTimeline.vue'

const STEPS: TimelineStep[] = [
  {
    step: 0,
    title: 'Potvrzeno',
    caption: 'Zboží je na cestě',
    icon: 'sym_o_delivery_truck_speed',
  },
  { step: 1, title: 'Kontrola', caption: 'Probíhá validace objednávky', icon: 'sym_o_search' },
  { step: 2, title: 'Připraveno', caption: 'Zboží čeká na příjmu', icon: 'sym_o_pallet' },
  { step: 3, title: 'Příjem zahájen', caption: 'Probíhá příjem', icon: 'sym_o_input' },
  { step: 4, title: 'Přijato', caption: 'Naskladněno', icon: 'warehouse' },
]

const props = defineProps<{ order: InboundWarehouseOrderSchema }>()
const step = computed(() => getInboundWarehouseOrderStep(props.order))
</script>
