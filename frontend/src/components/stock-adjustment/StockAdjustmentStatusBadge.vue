<template>
  <q-badge :color="ADJUSTMENT_STATUS_COLORS[status] ?? 'grey-7'" data-test="adjustment-status">
    {{ ADJUSTMENT_STATUS_LABELS[status] ?? status }}
  </q-badge>
</template>

<script setup lang="ts">
import {
  ADJUSTMENT_STATUS_COLORS,
  ADJUSTMENT_STATUS_LABELS,
} from '@/composables/use-stock-adjustment'

defineProps<{ status: string }>()
</script>
