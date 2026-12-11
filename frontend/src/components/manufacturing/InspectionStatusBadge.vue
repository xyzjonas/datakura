<template>
  <q-badge :color="meta.color" :label="meta.label" data-test="inspection-status" />
</template>

<script setup lang="ts">
import type { ManufacturingInspectionDataSchema } from '@/client'
import { computed } from 'vue'

const props = defineProps<{ status: ManufacturingInspectionDataSchema['status'] }>()

const STATUSES = {
  pending: { color: 'grey', label: 'Kontrola čeká' },
  in_progress: { color: 'warning', label: 'Kontrola probíhá' },
  completed: { color: 'positive', label: 'Kontrola hotová' },
} as const

const meta = computed(() => STATUSES[props.status])
</script>
