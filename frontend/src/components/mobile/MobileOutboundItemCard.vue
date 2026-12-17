<template>
  <div
    :class="[
      'rounded border border-l-8 p-3 flex flex-col gap-2 min-w-0',
      item.unavailable
        ? 'border-l-negative'
        : item.pending
          ? 'border-l-orange'
          : 'border-l-positive',
    ]"
    data-test="item-card"
  >
    <div class="flex items-start gap-2 min-w-0">
      <span class="text-xs font-bold text-muted flex-none pt-1">#{{ index + 1 }}</span>
      <div class="min-w-0 flex-1">
        <div class="text-base font-bold leading-tight break-words">{{ item.product.name }}</div>
        <div class="text-md text-muted break-all">{{ item.product.code }}</div>
      </div>
      <div class="flex-none text-right">
        <div class="text-2xl font-bold leading-none">{{ Number(item.amount) }}</div>
        <div class="text-xs text-muted">{{ item.unit_of_measure }}</div>
      </div>
    </div>

    <div class="flex flex-wrap gap-2 items-center">
      <span
        :class="[
          'text-xs font-bold',
          item.unavailable ? 'text-negative' : item.pending ? 'text-orange' : 'text-positive',
        ]"
        :data-test="item.unavailable ? 'unavailable' : undefined"
      >
        {{
          item.unavailable
            ? 'NEDOSTUPNÉ - NENÍ NA SKLADĚ'
            : item.pending
              ? 'K VYCHYSTÁNÍ'
              : 'PŘIŘAZENO'
        }}
      </span>
      <PackageTypeBadge
        v-if="item.desired_package_type_name"
        :package-type="item.desired_package_type_name"
      />
      <BatchCertificationBadges
        v-if="item.desired_batch_code"
        :batch-code="item.desired_batch_code"
        :certification="item.desired_batch_certification"
      />
      <CountryBadge :code="item.required_origin_country" tooltip="Požadovaná země původu" />
    </div>

    <div v-if="item.warehouse_item" class="text-sm text-muted break-words">
      <span v-if="item.warehouse_item.location">
        {{ item.warehouse_item.location.code }}
      </span>
      <span v-else class="italic">vychystáno</span>
      <span v-if="item.warehouse_item.primary_barcode" class="font-mono ml-2 break-all">
        {{ item.warehouse_item.primary_barcode }}
      </span>
    </div>

    <div v-if="item.pending && item.suggested_item" class="flex flex-col gap-1">
      <PickSuggestion :item="item.suggested_item" />
      <span v-if="Number(item.reserved_amount) > 0" class="text-xs text-muted" data-test="reserved">
        Rezervováno: {{ Number(item.reserved_amount) }} {{ item.unit_of_measure }}
      </span>
    </div>

    <template v-if="item.pending">
      <q-btn
        v-if="!item.unavailable"
        unelevated
        color="primary"
        icon="sym_o_playlist_add_check"
        label="Vychystat"
        class="touch-btn"
        data-test="pick"
        @click="pickDialog = true"
      />
      <q-btn
        flat
        dense
        color="warning"
        icon="sym_o_move_down"
        label="do podřízené"
        no-caps
        class="self-start"
        data-test="offload"
        @click="offloadDialog = true"
      />
    </template>
    <div v-else class="flex items-center gap-2">
      <PrintItemLabelButton
        gate="issue_note"
        :record-code="warehouseOrderCode"
        :item-id="item.id"
        :barcode="item.item_barcode"
        :text="item.product.name"
        data-test="print"
      />
      <UndoPickButton
        v-if="item.source_order_item_id != null"
        :warehouse-order-code="warehouseOrderCode"
        :item="item"
        @updated="(order) => emit('updated', order)"
      />
    </div>

    <MobilePickFlow
      v-model:show="pickDialog"
      :warehouse-order-code="warehouseOrderCode"
      :item="item"
      @confirm="reloadOrder"
    />
    <OffloadItemToChildOrderDialog
      v-model:show="offloadDialog"
      :item="offloadItem"
      @confirm="offload"
    />
  </div>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesWarehouseGetOutboundWarehouseOrder,
  warehouseApiRoutesWarehouseOffloadOutboundItemsToChildOrder,
  type OutboundWarehouseOrderItemSchema,
  type OutboundWarehouseOrderSchema,
  type WarehouseItemSchema,
} from '@/client'
import { useApi } from '@/composables/use-api'
import { computed, ref } from 'vue'
import PrintItemLabelButton from '../PrintItemLabelButton.vue'
import CountryBadge from '../CountryBadge.vue'
import PackageTypeBadge from '../PackageTypeBadge.vue'
import OffloadItemToChildOrderDialog from '../putaway/OffloadItemToChildOrderDialog.vue'
import BatchCertificationBadges from '../warehouse/BatchCertificationBadges.vue'
import PickSuggestion from '../putaway/PickSuggestion.vue'
import UndoPickButton from '../putaway/UndoPickButton.vue'
import MobilePickFlow from './MobilePickFlow.vue'

const props = defineProps<{
  index: number
  warehouseOrderCode: string
  item: OutboundWarehouseOrderItemSchema
}>()

const emit = defineEmits<{ (e: 'updated', order: OutboundWarehouseOrderSchema): void }>()

const { onResponse } = useApi()

const pickDialog = ref(false)
const offloadDialog = ref(false)

const offloadItem = computed<WarehouseItemSchema>(() => ({
  id: props.item.id,
  product: props.item.product,
  unit_of_measure: props.item.unit_of_measure,
  amount: Number(props.item.amount),
  tracking_level: 'FUNGIBLE',
  location: {
    warehouse_name: '',
    code: 'OUTBOUND',
    is_putaway: false,
    created: props.item.created,
    changed: props.item.changed,
  },
  package: null,
  batch: null,
  primary_barcode: null,
  inbound_order_code: null,
  created: props.item.created,
  changed: props.item.changed,
}))

const reloadOrder = async () => {
  const response = await warehouseApiRoutesWarehouseGetOutboundWarehouseOrder({
    path: { code: props.warehouseOrderCode },
  })
  const data = onResponse(response)
  if (data?.data) emit('updated', data.data)
}

const offload = async (itemId: number, amount: number) => {
  const response = await warehouseApiRoutesWarehouseOffloadOutboundItemsToChildOrder({
    path: { code: props.warehouseOrderCode },
    body: { items: [{ item_id: itemId, amount }] },
  })
  const data = onResponse(response)
  if (data?.data) emit('updated', data.data)
}
</script>
