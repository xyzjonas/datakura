<template>
  <q-btn
    flat
    dense
    round
    color="negative"
    icon="sym_o_undo"
    data-test="undo-pick"
    @click="dialog = true"
  >
    <q-tooltip>Zrušit vychystání</q-tooltip>
  </q-btn>
  <UndoPickDialog
    v-model:show="dialog"
    :warehouse-order-code="warehouseOrderCode"
    :item="item"
    @updated="(order) => $emit('updated', order)"
  />
</template>

<script setup lang="ts">
import type { OutboundWarehouseOrderItemSchema, OutboundWarehouseOrderSchema } from '@/client'
import { ref } from 'vue'
import UndoPickDialog from './UndoPickDialog.vue'

defineProps<{
  warehouseOrderCode: string
  item: OutboundWarehouseOrderItemSchema
}>()

defineEmits<{
  (e: 'updated', order: OutboundWarehouseOrderSchema): void
}>()

const dialog = ref(false)
</script>
