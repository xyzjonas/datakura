<template>
  <div class="flex items-center gap-2 mt-1">
    <q-btn
      flat
      dense
      no-caps
      size="sm"
      icon="sym_o_fact_check"
      label="Kontrola"
      data-test="inspection-open"
    />
    <InspectionStatusBadge v-if="item.inspection_status" :status="item.inspection_status" />
  </div>
</template>

<script setup lang="ts">
import type { ManufacturingOrderItemSchema } from '@/client'
import InspectionStatusBadge from './InspectionStatusBadge.vue'

defineProps<{ item: ManufacturingOrderItemSchema }>()
</script>
