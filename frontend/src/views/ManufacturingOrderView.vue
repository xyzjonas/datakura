<template>
  <div v-if="order" class="w-full flex flex-col gap-5">
    <div class="flex justify-between">
      <q-breadcrumbs class="mb-5">
        <q-breadcrumbs-el label="Home" :to="{ name: 'home' }" />
        <q-breadcrumbs-el label="Výrobní příkazy" :to="{ name: 'manufacturingOrders' }" />
        <q-breadcrumbs-el :label="order.code" />
      </q-breadcrumbs>
      <q-btn flat dense color="primary" icon="sym_o_query_stats" @click="auditDialog = true">
        <q-tooltip :offset="[0, 10]">Zobrazit historii</q-tooltip>
      </q-btn>
    </div>

    <div class="mb-2 flex justify-between items-start md:items-center flex-col md:flex-row gap-5">
      <div class="flex gap-2 items-center">
        <div>
          <span class="text-gray-5 flex items-center gap-1">POŽADAVEK VÝROBY</span>
          <h1 class="h1 mb-1">{{ order.code }}</h1>
          <div class="flex items-center gap-1">
            <h5>{{ order.code }}</h5>
            <CopyToClipBoardButton v-if="order.code" :text="order.code" />
          </div>
        </div>
        <ManufacturingOrderStateBadge :state="order.state" />
      </div>
      <DocumentHeaderActions>
        <template #print>
          <PrintRecordMenu :record-code="order.code" :documents="PRINT_DOCUMENTS" />
        </template>
        <template #edit>
          <q-btn
            v-if="isManufacturingOrderEditable(order)"
            unelevated
            color="primary"
            icon="edit"
            label="upravit"
            @click="editOrderDialog = true"
          />
        </template>
        <template #more>
          <ManufacturingOrderMenu
            :cancellable="order.state !== 'cancelled' && order.state !== 'completed'"
            @cancel="cancelDialog = true"
          />
        </template>
      </DocumentHeaderActions>
    </div>

    <div class="flex gap-5 flex-col md:flex-row">
      <ManufacturingOrderDetailsListCard
        :order="order"
        class="flex-1"
        @edit-outbound-order="outboundOrderDialog = true"
      />

      <LinkedEntitiesCard
        show-inbound-warehouse-orders
        show-outbound-warehouse-orders
        :inboundWarehouseOrders="order.inbound_warehouse_orders"
        :outboundWarehouseOrders="order.outbound_warehouse_orders"
        :manufacturingOrder="order"
        attachments-kind="manufacturing"
        :attachments-order-code="order.code"
        class="flex-1"
      />
    </div>

    <CommentCard v-if="order.note">{{ order.note }}</CommentCard>

    <ForegroundPanel v-if="$q.screen.gt.md">
      <ManufacturingOrderTimeline :state="order.state" />
    </ForegroundPanel>

    <OrderItemsHeader
      title="Položky výrobního příkazu"
      :disabled="!isManufacturingOrderEditable(order)"
      @add="addItemDialog = true"
    />

    <ManufacturingOrderProductsList
      v-model:items="order.items"
      :readonly="!isManufacturingOrderEditable(order)"
      :price-editable="order.price_editable"
      @edit-item="openEditItem"
      @remove-item="removeItem"
      @add-item="addItemDialog = true"
      @inspection="openInspection"
      @price="openPrice"
    />

    <ManufacturingItemPriceDialog
      v-if="priceItem"
      v-model:show="priceDialog"
      :item="priceItem"
      @save="savePrice"
    />

    <ManufacturingInspectionDialog
      v-if="inspectionItem"
      v-model:show="inspectionDialog"
      :order-code="order.code"
      :item-id="inspectionItem.id"
      @changed="onInspectionChanged"
    />

    <ManufacturingOrderItemDialog
      ref="addItemDialogComponent"
      v-model:show="addItemDialog"
      title="Přidat položku"
      @add-item="addItem"
    />
    <ManufacturingOrderItemDialog
      v-if="editingItem"
      v-model:show="editItemDialog"
      title="Upravit položku"
      :item-in="editingItem"
      @add-item="updateItem"
    />
    <ManufacturingOrderOutboundOrderDialog
      v-model:show="outboundOrderDialog"
      :current="order.outbound_order"
      @save="setOutboundOrder"
    />
    <ManufacturingOrderUpdateOrCreateDialog
      v-model:show="editOrderDialog"
      :order-in="order"
      submit-label="uložit"
      title="Upravit výrobní příkaz"
      @create-order="updateOrder"
    />
    <ConfirmDialog v-model="confirmDialog" title="Potvrdit výrobní příkaz?" @confirm="confirm">
      <span>
        Příkaz přejde do stavu
        <ManufacturingOrderStateBadge state="confirmed" />
        a bude vytvořena výdejka pro odeslání zboží na pracoviště.
      </span>
    </ConfirmDialog>
    <ConfirmDialog v-model="startDialog" title="Spustit výrobu?" @confirm="startProduction">
      <span>
        Příkaz přejde do stavu
        <ManufacturingOrderStateBadge state="in_progress" />
        a bude vytvořena příjemka pro příjem hotových produktů.
      </span>
      <PrintReceiptOption v-model="printReceipt" />
    </ConfirmDialog>
    <ConfirmDialog v-model="completeDialog" title="Dokončit výrobní příkaz?" @confirm="complete">
      <span>
        Příkaz přejde do stavu
        <ManufacturingOrderStateBadge state="completed" />
        a bude archivován.
      </span>
    </ConfirmDialog>
    <ConfirmDialog v-model:show="cancelDialog" title="Zrušit výrobní příkaz?" @confirm="cancel">
      <span>
        Příkaz bude označen jako
        <ManufacturingOrderStateBadge state="cancelled" />
        a bude archivován.
      </span>
    </ConfirmDialog>
    <AuditLogDialog
      v-model:show="auditDialog"
      source="manufacturing-order"
      :code="order.code"
      title="Historie změn výrobního příkazu"
    />

    <WorkflowActionBar v-if="workflowLabel" :label="workflowLabel" class="mt-auto">
      <ManufacturingOrderCta
        :state="order.state"
        :has-items="(order.items?.length ?? 0) > 0"
        @confirm="confirmDialog = true"
        @complete="completeDialog = true"
      />
    </WorkflowActionBar>
  </div>
  <ForegroundPanel v-else class="grid justify-center w-full content-center text-center">
    <span class="text-5xl text-gray-5">404</span>
    <span class="text-lg text-gray-5">VÝROBNÍ PŘÍKAZ NENALEZEN</span>
  </ForegroundPanel>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesManufacturingOrdersAddItemToManufacturingOrder,
  warehouseApiRoutesManufacturingOrdersGetManufacturingOrder,
  warehouseApiRoutesManufacturingOrdersRemoveItemFromManufacturingOrder,
  warehouseApiRoutesManufacturingOrdersTransitionManufacturingOrder,
  warehouseApiRoutesManufacturingOrdersUpdateItemInManufacturingOrder,
  warehouseApiRoutesManufacturingOrdersUpdateManufacturingOrder,
  type DocumentTarget,
  type ManufacturingOrderCreateOrUpdateSchema,
  type ManufacturingOrderItemCreateSchema,
  type ManufacturingOrderItemSchema,
  type ManufacturingOrderSchema,
} from '@/client'
import {
  warehouseApiRoutesManufacturingOrdersSetManufacturingItemPrice,
  warehouseApiRoutesManufacturingOrdersSetManufacturingOrderOutboundOrder,
} from '@/client/sdk.gen'
import CommentCard from '@/components/CommentCard.vue'
import DocumentHeaderActions from '@/components/document/DocumentHeaderActions.vue'
import WorkflowActionBar from '@/components/document/WorkflowActionBar.vue'
import PrintRecordMenu from '@/components/PrintRecordMenu.vue'
import ManufacturingOrderCta from '@/components/manufacturing/ManufacturingOrderCta.vue'
import ManufacturingOrderMenu from '@/components/manufacturing/ManufacturingOrderMenu.vue'
import { useQuasar } from 'quasar'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import PrintReceiptOption from '@/components/warehouse/PrintReceiptOption.vue'
import CopyToClipBoardButton from '@/components/CopyToClipBoardButton.vue'
import ForegroundPanel from '@/components/ForegroundPanel.vue'
import ManufacturingOrderDetailsListCard from '@/components/manufacturing/ManufacturingOrderDetailsListCard.vue'
import ManufacturingItemPriceDialog from '@/components/manufacturing/ManufacturingItemPriceDialog.vue'
import ManufacturingInspectionDialog from '@/components/manufacturing/ManufacturingInspectionDialog.vue'
import ManufacturingOrderItemDialog from '@/components/manufacturing/ManufacturingOrderItemDialog.vue'
import ManufacturingOrderProductsList from '@/components/manufacturing/ManufacturingOrderProductsList.vue'
import ManufacturingOrderStateBadge from '@/components/manufacturing/ManufacturingOrderStateBadge.vue'
import ManufacturingOrderTimeline from '@/components/manufacturing/ManufacturingOrderTimeline.vue'
import ManufacturingOrderOutboundOrderDialog from '@/components/manufacturing/ManufacturingOrderOutboundOrderDialog.vue'
import ManufacturingOrderUpdateOrCreateDialog from '@/components/manufacturing/ManufacturingOrderUpdateOrCreateDialog.vue'
import OrderItemsHeader from '@/components/order/OrderItemsHeader.vue'
import LinkedEntitiesCard from '@/components/order/LinkedEntitiesCard.vue'
import AuditLogDialog from '@/components/warehouse/AuditLogDialog.vue'
import { useApi } from '@/composables/use-api'
import { isManufacturingOrderEditable } from '@/constants/manufacturing-order'
import { computed, ref } from 'vue'

const props = defineProps<{ code: string }>()
const order = ref<ManufacturingOrderSchema>()

const { onResponse } = useApi()
const $q = useQuasar()

const response = await warehouseApiRoutesManufacturingOrdersGetManufacturingOrder({
  path: { order_code: props.code },
})
const data = onResponse(response)
if (data) {
  order.value = data.data
}

const addItemDialog = ref(false)
const addItemDialogComponent = ref<InstanceType<typeof ManufacturingOrderItemDialog>>()
const auditDialog = ref(false)

const addItem = async (item: ManufacturingOrderItemCreateSchema) => {
  if (!order.value) return
  const res = await warehouseApiRoutesManufacturingOrdersAddItemToManufacturingOrder({
    path: { order_code: order.value.code },
    body: item,
  })
  const itemData = onResponse(res)
  if (itemData) {
    order.value.items = [...(order.value.items ?? []), itemData.data]
    addItemDialogComponent.value?.reset()
  }
}

const editItemDialog = ref(false)
const editingItem = ref<ManufacturingOrderItemSchema>()

const openEditItem = (item: ManufacturingOrderItemSchema) => {
  editingItem.value = item
  editItemDialog.value = true
}

const updateItem = async (item: ManufacturingOrderItemCreateSchema) => {
  if (!order.value || !editingItem.value) return
  const res = await warehouseApiRoutesManufacturingOrdersUpdateItemInManufacturingOrder({
    path: { order_code: order.value.code, item_id: editingItem.value.id },
    body: item,
  })
  const itemData = onResponse(res)
  if (itemData) {
    order.value.items = order.value.items?.map((it) =>
      it.id === editingItem.value!.id ? itemData.data : it,
    )
    editItemDialog.value = false
    editingItem.value = undefined
  }
}

const inspectionDialog = ref(false)
const inspectionItem = ref<ManufacturingOrderItemSchema>()

const openInspection = (item: ManufacturingOrderItemSchema) => {
  inspectionItem.value = item
  inspectionDialog.value = true
}

const onInspectionChanged = (status: ManufacturingOrderItemSchema['inspection_status']) => {
  const id = inspectionItem.value?.id
  if (!order.value || id === undefined) return
  order.value.items = order.value.items?.map((it) =>
    it.id === id ? { ...it, inspection_status: status } : it,
  )
}

const priceDialog = ref(false)
const priceItem = ref<ManufacturingOrderItemSchema>()

const openPrice = (item: ManufacturingOrderItemSchema) => {
  priceItem.value = item
  priceDialog.value = true
}

const savePrice = async (added_price: number) => {
  if (!order.value || !priceItem.value) return
  const code = order.value.code
  const res = await warehouseApiRoutesManufacturingOrdersSetManufacturingItemPrice({
    path: { order_code: code, item_id: priceItem.value.id },
    body: { added_price },
  })
  if (!onResponse(res)) return
  // totals depend on all rows - reload the whole order
  const fresh = onResponse(
    await warehouseApiRoutesManufacturingOrdersGetManufacturingOrder({
      path: { order_code: code },
    }),
  )
  if (fresh) order.value = fresh.data
  priceDialog.value = false
}

const removeItem = async (itemId: number) => {
  if (!order.value) return
  const res = await warehouseApiRoutesManufacturingOrdersRemoveItemFromManufacturingOrder({
    path: { order_code: order.value.code, item_id: itemId },
  })
  const result = onResponse(res)
  if (result) {
    order.value.items = order.value.items?.filter((it) => it.id !== itemId)
  }
}

const editOrderDialog = ref(false)
const updateOrder = async (body: ManufacturingOrderCreateOrUpdateSchema) => {
  if (!order.value) return
  const result = await warehouseApiRoutesManufacturingOrdersUpdateManufacturingOrder({
    body,
    path: { order_code: order.value.code },
  })
  const updated = onResponse(result)
  if (updated) {
    order.value = updated.data
    editOrderDialog.value = false
  }
}

const outboundOrderDialog = ref(false)
const setOutboundOrder = async (code: string | null) => {
  if (!order.value) return
  const result = await warehouseApiRoutesManufacturingOrdersSetManufacturingOrderOutboundOrder({
    body: { outbound_order_code: code },
    path: { order_code: order.value.code },
  })
  const updated = onResponse(result)
  if (updated) {
    order.value = updated.data
    outboundOrderDialog.value = false
  }
}

const transition = async (action: 'next' | 'cancel', print?: boolean | null) => {
  if (!order.value) return
  const res = await warehouseApiRoutesManufacturingOrdersTransitionManufacturingOrder({
    path: { order_code: order.value.code },
    body: { action, print },
  })
  const updated = onResponse(res)
  if (updated) {
    order.value = updated.data
    if (updated.data.print_warning) {
      $q.notify({ type: 'warning', message: updated.data.print_warning })
    }
  }
}

const PRINT_DOCUMENTS: { target: DocumentTarget; label: string }[] = [
  { target: 'dimensional_report_cs', label: 'Rozměrový protokol (CS)' },
  { target: 'dimensional_report_en', label: 'Rozměrový protokol (EN)' },
]

const WORKFLOW_LABELS: Record<string, string> = {
  draft: 'Čeká na potvrzení',
  in_progress: 'Probíhá výroba',
}
const workflowLabel = computed(() => (order.value ? WORKFLOW_LABELS[order.value.state] : undefined))

const confirmDialog = ref(false)
const confirm = async () => {
  await transition('next')
  confirmDialog.value = false
}

const startDialog = ref(false)
const printReceipt = ref<boolean | null>(null)
const startProduction = async () => {
  await transition('next', printReceipt.value)
  startDialog.value = false
}

const completeDialog = ref(false)
const complete = async () => {
  await transition('next')
  completeDialog.value = false
}

const cancelDialog = ref(false)
const cancel = async () => {
  await transition('cancel')
  cancelDialog.value = false
}
</script>
