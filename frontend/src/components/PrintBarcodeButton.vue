<template>
  <q-btn
    flat
    dense
    round
    icon="sym_o_print"
    size="sm"
    :loading="loading"
    data-test="print-barcode"
    @click.stop="print"
  >
    <q-tooltip>Vytisknout štítek</q-tooltip>
  </q-btn>
</template>

<script setup lang="ts">
import { usePrint, type LabelGateContext } from '@/composables/use-print'
import { ref } from 'vue'

const props = withDefaults(
  defineProps<{ barcode: string; text?: string; context?: LabelGateContext }>(),
  { text: '' },
)

const { printBarcode } = usePrint()
const loading = ref(false)

const print = async () => {
  loading.value = true
  try {
    await printBarcode(props.barcode, props.text, undefined, props.context)
  } finally {
    loading.value = false
  }
}
</script>
