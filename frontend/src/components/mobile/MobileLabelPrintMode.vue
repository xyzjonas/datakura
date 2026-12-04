<template>
  <div class="flex flex-col gap-3" data-test="label-print-mode">
    <div class="flex items-center gap-2">
      <div class="flex-1 text-base font-bold">Tisk štítků</div>
      <q-btn
        flat
        no-caps
        color="primary"
        icon="sym_o_close"
        label="Zavřít"
        data-test="close-print-mode"
        @click="show = false"
      />
    </div>

    <ScanInput
      ref="scanRef"
      v-model:error="error"
      label="Naskenujte kód položky"
      :loading="printing"
      :debounce="300"
      @scan="onScan"
    />

    <div class="rounded border p-3 flex flex-col gap-1" data-test="print-status">
      <div class="text-sm text-muted">Vytištěno: {{ printed }}</div>
      <div v-if="last" class="text-base font-bold break-words" data-test="last-printed">
        {{ last }}
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import type { OutboundWarehouseOrderItemSchema } from '@/client'
import { useBeep } from '@/composables/use-beep'
import { usePrint } from '@/composables/use-print'
import { sameCode } from '@/utils/scan-classifier'
import { nextTick, ref } from 'vue'
import ScanInput from './ScanInput.vue'

/**
 * Scanner-only label printing: scan the barcode of a picked item, one label is printed,
 * ready for the next scan. The same barcode repeatedly = repeated labels (intended).
 */
const props = defineProps<{ items: OutboundWarehouseOrderItemSchema[] }>()
const show = defineModel<boolean>('show', { default: true })

const { printBarcode } = usePrint()
const { beep } = useBeep()

const scanRef = ref<{ focus: () => void } | null>(null)
const error = ref<string | null>(null)
const printing = ref(false)
const printed = ref(0)
const last = ref('')

const onScan = async (code: string) => {
  if (printing.value) return
  const item = props.items.find(
    (i) => !i.pending && sameCode(i.warehouse_item?.primary_barcode, code),
  )
  if (!item) {
    beep('error')
    error.value = `Kód ${code} nepatří k vychystané položce této výdejky`
    return
  }
  beep('ok')
  printing.value = true
  try {
    const ok = await printBarcode(code, item.product.name)
    if (ok) {
      beep('ok')
      printed.value++
      last.value = item.product.name
    } else {
      beep('error')
      error.value = 'Štítek se nepodařilo vytisknout'
    }
  } catch {
    beep('error')
    error.value = 'Štítek se nepodařilo vytisknout'
  } finally {
    printing.value = false
    void nextTick(() => scanRef.value?.focus())
  }
}
</script>
