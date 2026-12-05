<template>
  <div v-if="items.length > 0" class="flex flex-col gap-2">
    <TransitionGroup name="list" tag="div" class="flex flex-col gap-2">
      <InboundWarehouseItemEditableRow
        v-for="item in items"
        :key="item.id"
        :index="item.index"
        :item="item"
        :readonly="readonly"
        :allow-move="allowMove"
        :warehouse-order-code="warehouseOrderCode"
        :barcode="barcodeOf(item)"
        :gate="gate"
        @dissolve-item="() => $emit('dissolveItem', item.id)"
        @packaged="
          (newItems, batch, trackingType) =>
            $emit('packaged', item.id, newItems, batch, trackingType)
        "
        @remove="(amount) => $emit('removeItem', item.id, amount)"
        @moved="(location) => $emit('moved', item.warehouse_item_id!, location)"
        @offloaded="$emit('offloaded')"
        @corrected="$emit('corrected')"
      />
    </TransitionGroup>
  </div>
  <EmptyPanel v-else icon="sym_o_apps_outage">
    <div class="flex flex-col gap-2 items-start py-10">
      <h3 class="uppercase">{{ emptyLabel }}</h3>
      <span v-if="!readonly" class="link uppercase" @click="$emit('addItem')">přidat položku</span>
    </div>
  </EmptyPanel>
</template>

<script setup lang="ts">
import type {
  BatchSchema,
  InboundWarehouseOrderItemSchema,
  LabelGate,
  WarehouseItemSchema,
  WarehouseLocationSchema,
} from '@/client'
import type { TrackingType } from './InboundWarehouseOrderTrackDialog.vue'
import EmptyPanel from '../EmptyPanel.vue'
import InboundWarehouseItemEditableRow from './InboundWarehouseItemEditableRow.vue'

defineEmits<{
  (e: 'dissolveItem', itemId: number): void
  (e: 'removeItem', itemId: number, amount: number): void
  (e: 'addItem'): void
  (
    e: 'packaged',
    orderItemId: number,
    items: WarehouseItemSchema[],
    batch: BatchSchema | undefined,
    trackingType: TrackingType,
  ): void
  (e: 'moved', warehouseItemId: number, location: WarehouseLocationSchema): void
  (e: 'offloaded'): void
  (e: 'corrected'): void
}>()
const props = withDefaults(
  defineProps<{
    items: InboundWarehouseOrderItemSchema[]
    readonly?: boolean
    allowMove?: boolean
    warehouseOrderCode?: string
    emptyLabel?: string
    /** the materialised warehouse items of the order (their barcodes are printed) */
    warehouseItems?: WarehouseItemSchema[]
    gate?: LabelGate
  }>(),
  { emptyLabel: 'Žádné položky', warehouseItems: () => [], gate: undefined },
)

const barcodeOf = (item: InboundWarehouseOrderItemSchema) =>
  props.warehouseItems.find((w) => w.id === item.warehouse_item_id)?.primary_barcode ?? null
</script>
