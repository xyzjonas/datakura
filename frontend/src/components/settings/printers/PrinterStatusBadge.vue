<template>
  <q-badge :color="meta.color" class="py-1 px-2">
    {{ meta.label }}
    <q-tooltip v-if="tooltip">{{ tooltip }}</q-tooltip>
  </q-badge>
</template>

<script setup lang="ts">
import type { PrinterSchema } from '@/client'
import { computed } from 'vue'

const props = defineProps<{ printer: PrinterSchema }>()

const STATUSES = {
  online: { label: 'online', color: 'positive' },
  offline: { label: 'offline', color: 'negative' },
  unknown: { label: 'neznámý', color: 'grey-7' },
} as const

const meta = computed(() => STATUSES[props.printer.status ?? 'unknown'])

const tooltip = computed(() => {
  const parts: string[] = []
  if (props.printer.status_checked_at) {
    parts.push(`Ověřeno ${new Date(props.printer.status_checked_at).toLocaleString('cs-CZ')}`)
  }
  if (props.printer.status_error) parts.push(props.printer.status_error)
  return parts.join(' - ')
})
</script>
