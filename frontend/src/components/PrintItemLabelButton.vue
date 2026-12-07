<template>
  <q-btn
    v-if="compact"
    flat
    dense
    round
    icon="sym_o_print"
    size="sm"
    :loading="loading"
    @click.stop="print"
  >
    <q-tooltip>Vytisknout štítek</q-tooltip>
  </q-btn>
  <q-btn
    v-else
    outline
    no-caps
    color="primary"
    icon="sym_o_print"
    label="Štítek"
    class="touch-btn"
    :loading="loading"
    @click="print"
  />
</template>

<script setup lang="ts">
import type { LabelGate } from '@/client'
import { usePrint } from '@/composables/use-print'
import { ref } from 'vue'

/**
 * Prints the label of one order item at a gate of the order flow. One click = one label,
 * clicking again prints another (only blocked while the request is in flight).
 */
const props = withDefaults(
  defineProps<{
    gate: LabelGate
    recordCode: string
    itemId: number
    barcode?: string | null
    text?: string
    /** small icon-only button (desktop lists) instead of the big handheld one */
    compact?: boolean
  }>(),
  { barcode: null, text: '' },
)

const { printBarcode } = usePrint()
const loading = ref(false)

const print = async () => {
  if (loading.value) return
  loading.value = true
  try {
    await printBarcode(props.barcode ?? '', props.text, undefined, {
      gate: props.gate,
      recordCode: props.recordCode,
      itemId: props.itemId,
    })
  } finally {
    loading.value = false
  }
}
</script>
