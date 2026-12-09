<template>
  <MobileFlowDialog
    v-model:show="show"
    title="Tisk štítků"
    :subtitle="order.code"
    :loading="printing"
  >
    <q-btn
      color="primary"
      icon="sym_o_print"
      :label="`Vytisknout vše (${printable.length})`"
      :disable="printable.length === 0"
      :loading="printing"
      class="w-full"
      data-test="print-all"
      @click="onPrintAll"
    />

    <ScanInput
      v-model:error="error"
      label="Naskenujte položku"
      :loading="printing"
      @scan="onScan"
    />

    <div
      v-if="lastPrinted"
      class="rounded border border-positive p-3 flex items-center gap-2 text-positive min-w-0"
      data-test="last-printed"
    >
      <q-icon name="sym_o_print" size="28px" class="flex-none" />
      <div class="min-w-0">
        <div class="text-base font-bold break-words">{{ lastPrinted.product.name }}</div>
        <div class="text-xs text-muted break-all">{{ lastPrinted.item_barcode }}</div>
      </div>
      <span class="ml-auto text-lg font-bold flex-none">{{ printedCount }}×</span>
    </div>
    <div v-else class="text-center text-muted py-6" data-test="hint">
      Každý sken vytiskne jeden štítek vychystané položky.
    </div>
  </MobileFlowDialog>
</template>

<script setup lang="ts">
import type { OutboundWarehouseOrderItemSchema, OutboundWarehouseOrderSchema } from '@/client'
import { usePrint } from '@/composables/use-print'
import { computed, ref } from 'vue'
import MobileFlowDialog from './MobileFlowDialog.vue'
import ScanInput from './ScanInput.vue'

/**
 * Print mode of a výdejka: every scan of a picked item's barcode prints its label right
 * away (matching is local, no API call), ready for the next scan.
 */
const props = defineProps<{ order: OutboundWarehouseOrderSchema }>()
const show = defineModel<boolean>('show', { default: false })

const { printBarcode, printBarcodes } = usePrint()

const error = ref<string | null>(null)
const printing = ref(false)
const lastPrinted = ref<OutboundWarehouseOrderItemSchema | null>(null)
const printedCount = ref(0)

/** Rows with a known item barcode that are available (one label per row). */
const printable = computed(() =>
  props.order.order_items.filter((i) => !i.unavailable && i.item_barcode),
)

const onPrintAll = async () => {
  if (printable.value.length === 0) return
  printing.value = true
  try {
    const rows = printable.value
    const sent = await printBarcodes(
      rows.map((i) => ({
        barcode: i.item_barcode as string,
        text: i.product.name,
        context: { gate: 'issue_note', recordCode: props.order.code, itemId: i.id },
      })),
    )
    if (sent < rows.length) {
      error.value = `Vytištěno ${sent} z ${rows.length} štítků`
    }
  } finally {
    printing.value = false
  }
}

const onScan = async (code: string) => {
  const item = props.order.order_items.find((i) => !i.pending && i.item_barcode === code)
  if (!item) {
    error.value = `Kód ${code} nepatří k žádné vychystané položce`
    return
  }
  printing.value = true
  try {
    const ok = await printBarcode(code, item.product.name, undefined, {
      gate: 'issue_note',
      recordCode: props.order.code,
      itemId: item.id,
    })
    if (!ok) return
    printedCount.value = lastPrinted.value?.id === item.id ? printedCount.value + 1 : 1
    lastPrinted.value = item
  } finally {
    printing.value = false
  }
}
</script>
