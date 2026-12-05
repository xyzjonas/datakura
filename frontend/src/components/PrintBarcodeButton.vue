<template>
  <q-btn
    flat
    dense
    round
    icon="sym_o_print"
    size="sm"
    :loading="loading"
    :disable="!barcode"
    data-test="print-barcode"
    @click.stop="print"
  >
    <q-tooltip>{{
      barcode ? 'Vytisknout štítek' : 'Štítek nelze vytisknout – chybí čárový kód'
    }}</q-tooltip>
  </q-btn>
</template>

<script setup lang="ts">
import { usePrint, type LabelGateContext } from '@/composables/use-print'
import { ref } from 'vue'

const props = withDefaults(
  defineProps<{ barcode?: string | null; text?: string; context?: LabelGateContext }>(),
  { text: '' },
)

const { printBarcode } = usePrint()
const loading = ref(false)

const print = async () => {
  if (!props.barcode) return
  loading.value = true
  try {
    await printBarcode(props.barcode, props.text, undefined, props.context)
  } finally {
    loading.value = false
  }
}
</script>
