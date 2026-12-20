<template>
  <q-badge :color="config.color" :label="config.label" data-test="invoice-status" />
</template>

<script setup lang="ts">
import type { InvoiceSchema } from '@/client'
import { computed } from 'vue'

const props = defineProps<{ status: InvoiceSchema['status'] }>()

const mapping: Record<InvoiceSchema['status'], { label: string; color: string }> = {
  awaiting_payment: { label: 'Čeká na úhradu', color: 'orange-8' },
  paid: { label: 'Uhrazeno', color: 'positive' },
}

const config = computed(() => mapping[props.status] ?? { label: props.status, color: 'grey-7' })
</script>
