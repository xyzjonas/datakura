<template>
  <div
    :class="[
      'flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 flex-1 py-1 border border-l-3 rounded-sm px-5 py-4 min-h-30',
      item.pending ? 'border-l-orange' : 'border-l-positive',
      'relative',
    ]"
  >
    <div class="flex gap-4 items-start lg:items-center min-w-0">
      <IndexRectangle :index="index + 1" />
      <div class="flex flex-col gap-1 min-w-0">
        <span :class="['text-xs font-bold', item.pending ? 'text-orange' : 'text-positive']">
          {{ item.pending ? 'K NASKLADNĚNÍ' : 'HOTOVO' }}
        </span>
        <router-link :to="{ name: 'productDetail', params: { productCode: item.product.code } }">
          <h5 class="link text-lg">{{ item.product.name }}</h5>
        </router-link>
        <span class="font-mono text-xs text-[#6d6d6d]">{{ item.product.code }}</span>

        <div class="flex flex-wrap gap-2 items-center">
          <WarehouseItemAmountBadge :item="amountBadgeItem" />
          <TrackingLevelBadge :level="item.tracking_level" />
          <PackageTypeBadge v-if="item.package" :package-type="item.package.type" />
          <BatchBadge v-if="item.batch_barcode" :batch-code="item.batch_barcode" />
          <CertificationBadge
            v-if="item.certification"
            link
            :requires-certification="true"
            :certification="item.certification"
          />
          <CountryBadge :code="item.origin_country" />
          <ItemPill
            v-if="missingWeight"
            variant="danger"
            icon="sym_o_warning"
            data-test="missing-weight"
          >
            Chybí hmotnost
          </ItemPill>
          <ItemPill
            v-if="item.product.customs_declaration_group"
            variant="outline"
            icon="sym_o_assured_workload"
          >
            {{ item.product.customs_declaration_group }}
          </ItemPill>
          <ItemPill
            v-else
            variant="warning"
            icon="sym_o_assured_workload"
            data-test="missing-customs"
          >
            CHYBÍ CELNÍ KÓD
          </ItemPill>
          <ItemPill
            v-if="item.outbound_order_code"
            variant="info"
            class="cursor-pointer"
            data-test="outbound-order-pill"
            @click="
              $router.push({
                name: 'warehouseOutboundOrderDetail',
                params: { code: item.outbound_order_code },
              })
            "
          >
            VÝDEJKA {{ item.outbound_order_code }}
          </ItemPill>
        </div>

        <div
          v-if="item.warehouse_item_id"
          class="text-sm text-gray-6 absolute right-[-6px] top-[-6px] light:bg-white dark:bg-dark"
        >
          <WarehouseItemLink :item-id="item.warehouse_item_id!" />
        </div>
      </div>
    </div>

    <div
      v-if="showPrimary || showMenu || showPrint"
      class="flex items-center gap-2 self-end lg:self-center mt-5 lg:mt-0 lg:w-50 shrink-0 justify-end"
    >
      <PrintItemLabelButton
        v-if="showPrint"
        compact
        :gate="printGate!"
        :record-code="warehouseOrderCode!"
        :item-id="item.id"
        :text="item.product.name"
        data-test="print-label"
      />
      <q-btn
        v-if="isReadyToBeTracked"
        color="primary"
        unelevated
        no-caps
        icon="sym_o_qr_code_scanner"
        label="Evidovat"
        data-test="primary-btn"
        @click="setItemTrackingDialog = true"
      />
      <q-btn
        v-else-if="allowMove"
        unelevated
        no-caps
        icon="sym_o_place_item"
        label="Naskladnit"
        color="primary"
        data-test="primary-btn"
        @click="moveDialog = true"
      />
      <DocumentActionsMenu v-if="showMenu">
        <q-item v-close-popup clickable data-test="offload-btn" @click="offloadDialog = true">
          <q-item-section avatar><q-icon name="sym_o_move_down" /></q-item-section>
          <q-item-section>Do podřízené</q-item-section>
        </q-item>
        <q-item
          v-close-popup
          clickable
          data-test="correction-btn"
          :class="{ 'text-negative': missingWeight }"
          @click="correctionDialog = true"
        >
          <q-item-section avatar><q-icon name="sym_o_edit_note" /></q-item-section>
          <q-item-section>Korekce</q-item-section>
        </q-item>
        <q-item
          v-if="isTracked"
          v-close-popup
          clickable
          data-test="dissolve-btn"
          @click="dissolveDialog = true"
        >
          <q-item-section avatar><q-icon name="close" /></q-item-section>
          <q-item-section>Zrušit evidenci</q-item-section>
        </q-item>
        <template #danger>
          <q-item
            v-close-popup
            clickable
            class="text-[#d92b2b]"
            data-test="remove-btn"
            @click="removeItemDialog = true"
          >
            <q-item-section avatar><q-icon name="delete" /></q-item-section>
            <q-item-section>Dobropis</q-item-section>
          </q-item>
        </template>
      </DocumentActionsMenu>
    </div>
  </div>
  <ProductCustomsWeightDialog
    v-model:show="correctionDialog"
    :product="item.product"
    @saved="$emit('corrected')"
  />
  <InboundWarehouseOrderTrackDialog
    v-model:show="setItemTrackingDialog"
    :item="asOrderItem"
    :tracking-type-in="trackingType"
    :locked-batch-code="item.pending ? item.batch_barcode : null"
    @packaged="(items, batch, trackingType) => $emit('packaged', items, batch, trackingType)"
  />
  <InboundWarehouseOrderRemoveItemDialog
    v-model:show="removeItemDialog"
    :item="asOrderItem"
    @remove="(amount) => $emit('remove', amount)"
  />
  <ConfirmDialog
    v-model:show="dissolveDialog"
    title="Zrušit balení/evidenci?"
    @confirm="$emit('dissolveItem')"
  >
    <div>
      Položka ztratí zvolený typ balení a bude nadále v systému evidována pouze jako
      <PackageTypeBadge :package-type="undefined" />.
    </div>
  </ConfirmDialog>
  <LocationSelectionDialog
    v-model:show="moveDialog"
    :item="asOrderItem"
    @confirm="(location) => $emit('moved', location)"
  />
  <OffloadItemToChildOrderDialog
    v-model:show="offloadDialog"
    :item="asOffloadItem"
    :loading="offloadLoading"
    @confirm="onOffload"
  />
</template>

<script setup lang="ts">
import type {
  BatchSchema,
  InboundWarehouseOrderItemSchema,
  LabelGate,
  WarehouseItemSchema,
  WarehouseLocationSchema,
} from '@/client'
import { warehouseApiRoutesWarehouseOffloadItemsToChildOrder } from '@/client'
import { computed, ref } from 'vue'
import PrintItemLabelButton from '../PrintItemLabelButton.vue'
import BatchBadge from '../warehouse/BatchBadge.vue'
import CertificationBadge from '../certification/CertificationBadge.vue'
import CountryBadge from '../CountryBadge.vue'
import ConfirmDialog from '../ConfirmDialog.vue'
import PackageTypeBadge from '../PackageTypeBadge.vue'
import TrackingLevelBadge from '../warehouse/TrackingLevelBadge.vue'
import WarehouseItemAmountBadge from '../warehouse/WarehouseItemAmountBadge.vue'
import InboundWarehouseOrderRemoveItemDialog from './InboundWarehouseOrderRemoveItemDialog.vue'
import InboundWarehouseOrderTrackDialog, {
  type TrackingType,
} from './InboundWarehouseOrderTrackDialog.vue'
import LocationSelectionDialog from './LocationSelectionDialog.vue'
import OffloadItemToChildOrderDialog from './OffloadItemToChildOrderDialog.vue'
import WarehouseItemLink from '../links/WarehouseItemLink.vue'
import IndexRectangle from '../IndexRectangle.vue'
import DocumentActionsMenu from '../document/DocumentActionsMenu.vue'
import ItemPill from './ItemPill.vue'
import ProductCustomsWeightDialog from '../product/ProductCustomsWeightDialog.vue'

const props = defineProps<{
  index: number
  item: InboundWarehouseOrderItemSchema
  allowMove?: boolean
  readonly?: boolean
  warehouseOrderCode?: string
  /** gate whose label the item's print button prints (no button without it) */
  printGate?: LabelGate
}>()

const emit = defineEmits<{
  (e: 'dissolveItem'): void
  (e: 'remove', amount: number): void
  (
    e: 'packaged',
    items: WarehouseItemSchema[],
    batch: BatchSchema | undefined,
    trackingType: TrackingType,
  ): void
  (e: 'moved', location: WarehouseLocationSchema): void
  (e: 'offloaded'): void
  (e: 'corrected'): void
}>()

const dummyLocation = computed(() => ({
  warehouse_name: '',
  code: props.item.pending ? 'PRIJEM' : 'HOTOVO',
  is_putaway: props.item.pending,
  created: props.item.created,
  changed: props.item.changed,
}))

/** Adapter for dialogs using order item ID (dissolve, track, remove) */
const asOrderItem = computed<WarehouseItemSchema>(() => ({
  id: props.item.id,
  product: props.item.product,
  unit_of_measure: props.item.unit_of_measure,
  amount: Number(props.item.amount),
  tracking_level: props.item.tracking_level,
  package: props.item.package ?? null,
  location: dummyLocation.value,
  batch: null,
  primary_barcode: null,
  inbound_order_code: null,
  created: props.item.created,
  changed: props.item.changed,
}))

/** Adapter for offload dialog — needs warehouse item ID */
const asOffloadItem = computed<WarehouseItemSchema>(() => ({
  ...asOrderItem.value,
  id: props.item.warehouse_item_id ?? props.item.id,
}))

const amountBadgeItem = computed(() => ({
  amount: Number(props.item.amount),
  unit_of_measure: props.item.unit_of_measure,
}))

const setItemTrackingDialog = ref(false)
const dissolveDialog = ref(false)
const removeItemDialog = ref(false)
const moveDialog = ref(false)
const offloadDialog = ref(false)
const offloadLoading = ref(false)
const correctionDialog = ref(false)

const missingWeight = computed(() => props.item.product.unit_weight <= 0)

const trackingType = computed<TrackingType>(() => (props.item.package?.type ? 'package' : ''))

const isTracked = computed(() => !props.readonly && props.item.tracking_level !== 'FUNGIBLE')

const isReadyToBeTracked = computed(
  () => props.item.tracking_level === 'FUNGIBLE' && !props.readonly,
)

const showPrimary = computed(() => isReadyToBeTracked.value || !!props.allowMove)
const showMenu = computed(() => !props.readonly)
const showPrint = computed(
  () => !!props.printGate && !!props.warehouseOrderCode && !!props.item.warehouse_item_id,
)

const onOffload = async (itemId: number, amount: number) => {
  if (!props.warehouseOrderCode) return
  offloadLoading.value = true
  try {
    await warehouseApiRoutesWarehouseOffloadItemsToChildOrder({
      path: { code: props.warehouseOrderCode },
      body: { items: [{ item_id: itemId, amount }] },
    })
    emit('offloaded')
  } finally {
    offloadLoading.value = false
  }
}
</script>
