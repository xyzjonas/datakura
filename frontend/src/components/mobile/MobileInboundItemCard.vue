<template>
  <div
    :class="[
      'flex flex-col gap-2 border border-l-8 rounded p-3 min-w-0',
      item.pending ? 'border-l-orange' : 'border-l-positive',
    ]"
    data-test="inbound-item-card"
  >
    <div class="flex items-start justify-between gap-2 min-w-0">
      <div class="min-w-0">
        <span :class="['text-xs font-bold', item.pending ? 'text-orange' : 'text-positive']">
          {{ item.pending ? 'K NASKLADNĚNÍ' : 'HOTOVO' }}
        </span>
        <PendingWriteMarker :subject="`inbound-item:${item.id}`" class="ml-2" />
        <div class="text-base font-bold break-words leading-tight">{{ item.product.name }}</div>
        <div class="text-xs text-muted break-all">{{ item.product.code }}</div>
      </div>
      <div class="flex-none text-right">
        <span class="text-2xl font-bold">{{ Number(item.amount) }}</span>
        <span class="text-sm text-gray-6 ml-1">{{ item.unit_of_measure }}</span>
      </div>
    </div>

    <div class="flex flex-wrap gap-1 items-center">
      <TrackingLevelBadge :level="item.tracking_level" />
      <PackageTypeBadge v-if="item.package" :package-type="item.package.type" />
      <BatchBadge v-if="item.batch_barcode" :batch-code="item.batch_barcode" />
      <CertificationBadge
        v-if="item.certification"
        :requires-certification="true"
        :certification="item.certification"
      />
      <CountryBadge :code="item.origin_country" />
    </div>

    <div v-if="location" class="text-sm flex items-center gap-1 min-w-0">
      <q-icon name="sym_o_location_on" size="18px" class="flex-none" />
      <span class="truncate" data-test="item-location">{{ location }}</span>
    </div>

    <div
      v-if="canPutaway || barcode"
      class="grid gap-2"
      :class="canPutaway && barcode ? 'grid-cols-2' : 'grid-cols-1'"
    >
      <q-btn
        v-if="canPutaway"
        unelevated
        no-caps
        color="primary"
        icon="sym_o_place_item"
        label="Naskladnit"
        class="touch-btn"
        data-test="item-putaway"
        @click="$emit('putaway')"
      />
      <q-btn
        v-if="barcode"
        outline
        no-caps
        color="primary"
        icon="sym_o_print"
        label="Štítek"
        class="touch-btn"
        :loading="printing"
        data-test="item-print"
        @click="print"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import type { InboundWarehouseOrderItemSchema, LabelGate, WarehouseItemSchema } from '@/client'
import { usePrint } from '@/composables/use-print'
import PendingWriteMarker from '../PendingWriteMarker.vue'
import { computed, ref } from 'vue'
import CertificationBadge from '../certification/CertificationBadge.vue'
import CountryBadge from '../CountryBadge.vue'
import PackageTypeBadge from '../PackageTypeBadge.vue'
import BatchBadge from '../warehouse/BatchBadge.vue'
import TrackingLevelBadge from '../warehouse/TrackingLevelBadge.vue'

const props = defineProps<{
  item: InboundWarehouseOrderItemSchema
  warehouseOrderCode: string
  /** where in the order flow the label is printed (selects the configured label) */
  gate: LabelGate
  /** the materialised warehouse items of the order (labels / current locations) */
  warehouseItems: WarehouseItemSchema[]
  /** whether the order state allows putaway (pending / started) */
  allowPutaway: boolean
}>()

defineEmits<{ (e: 'putaway'): void }>()

const { printBarcode } = usePrint()
const printing = ref(false)

const warehouseItem = computed(() =>
  props.warehouseItems.find((i) => i.id === props.item.warehouse_item_id),
)
const barcode = computed(() => warehouseItem.value?.primary_barcode ?? null)
const location = computed(() => warehouseItem.value?.location?.code ?? null)
const canPutaway = computed(
  () => props.allowPutaway && props.item.pending && !!props.item.warehouse_item_id,
)

const print = async () => {
  if (!barcode.value) return
  printing.value = true
  try {
    await printBarcode(barcode.value, props.item.product.name, undefined, {
      gate: props.gate,
      recordCode: props.warehouseOrderCode,
      itemId: props.item.id,
    })
  } finally {
    printing.value = false
  }
}
</script>
