<template>
  <q-badge
    :color="meta.color"
    :class="meta.class"
    :label="meta.label"
    data-test="inspection-status"
  />
</template>

<script setup lang="ts">
import type { ManufacturingInspectionDataSchema } from '@/client'
import { computed } from 'vue'

const props = defineProps<{ status: ManufacturingInspectionDataSchema['status'] }>()

const STATUSES = {
  pending: { color: undefined, class: 'bg-gray-500 text-white', label: 'Kontrola čeká' },
  in_progress: { color: 'warning', class: '', label: 'Kontrola probíhá' },
  completed: { color: 'positive', class: '', label: 'Kontrola hotová' },
} as const

const meta = computed(() => STATUSES[props.status])
</script>
