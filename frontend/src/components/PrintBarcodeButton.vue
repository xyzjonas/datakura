<template>
  <q-btn flat dense round icon="sym_o_print" size="sm" :loading="loading" @click.stop="print">
    <q-tooltip>Vytisknout štítek</q-tooltip>
  </q-btn>
</template>

<script setup lang="ts">
import { usePrint } from '@/composables/use-print'
import { ref } from 'vue'

const props = withDefaults(defineProps<{ barcode: string; text?: string }>(), { text: '' })

const { printBarcode } = usePrint()
const loading = ref(false)

const print = async () => {
  loading.value = true
  try {
    await printBarcode(props.barcode, props.text)
  } finally {
    loading.value = false
  }
}
</script>
