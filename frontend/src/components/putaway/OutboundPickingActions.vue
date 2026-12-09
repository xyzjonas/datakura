<template>
  <div class="flex gap-2">
    <q-btn
      v-if="editable"
      outline
      no-caps
      color="primary"
      icon="sym_o_route"
      label="Přepočítat itinerář"
      :loading="reoptimizing"
      data-test="reoptimize"
      @click="reoptimize"
    >
      <q-tooltip :offset="[0, 10]"
        >Znovu navrhne položky k vychystání pro nevychystané řádky</q-tooltip
      >
    </q-btn>
    <q-btn
      outline
      no-caps
      color="primary"
      icon="sym_o_print"
      label="Tisknout všechny štítky"
      :disable="labels.length === 0"
      :loading="printing"
      data-test="print-all-labels"
      @click="printAll"
    />
  </div>
</template>

<script setup lang="ts">
import type { OutboundWarehouseOrderSchema } from '@/client'
import { usePickingItinerary } from '@/composables/use-picking-itinerary'
import { usePrint } from '@/composables/use-print'
import { computed, ref } from 'vue'

/** Picking itinerary actions of a výdejka: re-run the planner, print one label per row. */
const order = defineModel<OutboundWarehouseOrderSchema>('order', { required: true })

const { printBarcodes } = usePrint()
const { editable, reoptimizing, reoptimize } = usePickingItinerary(order)

// every row that points at a concrete item (picked or suggested)
const labels = computed(() =>
  order.value.order_items
    .filter((row) => !row.unavailable)
    .map((row) => ({
      barcode: row.item_barcode ?? '',
      text: row.product.name,
      context: { gate: 'issue_note' as const, recordCode: order.value.code, itemId: row.id },
    })),
)

const printing = ref(false)
const printAll = async () => {
  printing.value = true
  try {
    await printBarcodes(labels.value)
  } finally {
    printing.value = false
  }
}
</script>
