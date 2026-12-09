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
import {
  warehouseApiRoutesWarehouseReoptimizeOutboundWarehouseOrder,
  type OutboundWarehouseOrderSchema,
} from '@/client'
import { useApi } from '@/composables/use-api'
import { usePrint } from '@/composables/use-print'
import { computed, ref } from 'vue'

/** Picking itinerary actions of a výdejka: re-run the planner, print one label per row. */
const order = defineModel<OutboundWarehouseOrderSchema>('order', { required: true })

const { onResponse } = useApi()
const { printBarcodes } = usePrint()

const editable = computed(() => ['pending', 'started'].includes(order.value.state))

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

const reoptimizing = ref(false)
const reoptimize = async () => {
  reoptimizing.value = true
  try {
    const response = await warehouseApiRoutesWarehouseReoptimizeOutboundWarehouseOrder({
      path: { code: order.value.code },
    })
    const data = onResponse(response)
    if (data?.data) order.value = data.data
  } finally {
    reoptimizing.value = false
  }
}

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
