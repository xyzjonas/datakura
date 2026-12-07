<template>
  <MobileInboundOrderDetail v-if="order && scannerMode" v-model:order="order" />
  <div v-else-if="order" class="flex flex-col gap-5 flex-1">
    <div class="flex justify-between flex-wrap">
      <q-breadcrumbs class="mb-5 flex-[3]">
        <q-breadcrumbs-el label="Domů" :to="{ name: 'home' }" />
        <q-breadcrumbs-el label="Příjemky" :to="{ name: 'warehouseInboundOrders' }" />
        <q-breadcrumbs-el :label="order.code" />
      </q-breadcrumbs>
      <div class="flex flex-col items-end gap-3 flex-1">
        <OrderProgress :order="order" class="flex-1 h-6 w-full" />
        <q-btn flat color="primary" icon-right="sym_o_query_stats" @click="auditDialog = true">
          <q-tooltip :offset="[0, 10]">Zobrazit historii</q-tooltip>
        </q-btn>
      </div>
    </div>

    <div class="mb-2 flex gap-2 justify-between items-center">
      <div class="flex gap-2 items-center">
        <div>
          <span class="text-gray-5 flex items-center gap-1">PŘÍJEMKA</span>
          <h1 class="h1 mb-1">{{ order.code }}</h1>
          <div class="flex items-center gap-1">
            <h5>{{ order.code }}</h5>
            <CopyToClipBoardButton v-if="order.code" :text="order.code" />
          </div>
        </div>
        <div class="min-w-xs flex flex-col gap-2 items-start">
          <InboundWarehouseOrderStateBadge :state="order.state" />
        </div>
      </div>
      <DocumentHeaderActions>
        <template #print>
          <PrintRecordMenu
            :record-code="order.code"
            :documents="[{ target: 'goods_receipt', label: 'Příjemka' }]"
          />
        </template>
      </DocumentHeaderActions>
    </div>
    <div class="flex gap-5">
      <CustomerCard
        v-if="parentOrderPartner(order.order)"
        :customer="parentOrderPartner(order.order)"
        :title="parentOrderPartnerLabel(order.order)"
        class="flex-1"
      />
      <LinkedEntitiesCard
        :show-inbound-order="order.order.type !== 'Outbound'"
        :inbound-order="order.order"
        :show-outbound-order="order.order.type === 'Outbound'"
        :outbound-order="order.order"
        show-credit-note
        :credit-note="order.credit_note"
        :show-parent-inbound-warehouse-order="!!order.parent_order"
        :parent-inbound-warehouse-order="order.parent_order"
        :show-child-inbound-warehouse-orders="!!order.child_orders?.length"
        :child-inbound-warehouse-orders="order.child_orders"
        class="flex-1"
      />
    </div>

    <ForegroundPanel v-if="order.state != 'in transit'">
      <InboundWarehouseOrderTimeline :order="order" />
    </ForegroundPanel>

    <div v-if="order.state != 'in transit'" class="flex items-center justify-between mb-1 mt-3">
      <div>
        <span class="text-gray-5 text-xs">Položky k naskladnění</span>
        <div class="text-sm text-gray-6 mt-1">
          Hotovo {{ doneItems.length }} / {{ order.order_items.length }}
        </div>
      </div>
      <span v-if="Number(order.total_price_at_receipt) > 0" class="text-sm text-gray-6">
        Celková cena příjmu:
        <strong class="text-lg text-primary"
          >{{ Number(order.total_price_at_receipt).toFixed(2) }} {{ order.currency }}</strong
        >
      </span>
    </div>

    <div v-if="order.state != 'in transit'" class="flex gap-2 my-1">
      <q-btn
        :outline="!showPending"
        :color="showPending ? 'primary' : 'gray-5'"
        :label="`K naskladnění (${todoItems.length})`"
        icon="sym_o_call_received"
        no-caps
        @click="showPending = !showPending"
      />
      <q-btn
        :outline="!showDone"
        :color="showDone ? 'positive' : 'gray-5'"
        :label="`Hotovo (${doneItems.length})`"
        icon="sym_o_task_alt"
        no-caps
        @click="showDone = !showDone"
      />
      <q-btn
        v-if="isReturnReceipt && order.state === 'draft'"
        class="ml-auto"
        unelevated
        no-caps
        size="lg"
        color="primary"
        icon="sym_o_qr_code_scanner"
        label="Skenovat existující zboží"
        data-test="scan-existing-goods"
        @click="scanDialog = true"
      >
        <q-tooltip :offset="[0, 10]">
          Vrácené zboží najít podle původního čárového kódu - žádná nová položka nevznikne
        </q-tooltip>
      </q-btn>
    </div>

    <ReturnedItemScanDialog
      v-if="isReturnReceipt"
      v-model:show="scanDialog"
      :order-code="order.code"
      @claimed="(updated) => (order = updated)"
    />

    <InboundWarehouseOrderItemsList
      v-if="showPending"
      :items="todoItems"
      :empty-label="emptyItemsLabel('inbound', 'pending', hasItems)"
      :readonly="order.state !== 'draft'"
      :allow-move="order.state === 'pending' || order.state === 'started'"
      :warehouse-order-code="order.code"
      :print-gate="printGate"
      @packaged="updateOrderItems"
      @dissolve-item="dissolveItem"
      @remove-item="removeItem"
      @moved="moveItem"
      @offloaded="fetchOrder"
      @corrected="fetchOrder"
    />

    <InboundWarehouseOrderItemsList
      v-if="showDone && hasItems"
      :items="doneItems"
      :empty-label="emptyItemsLabel('inbound', 'done', hasItems)"
      readonly
      :allow-move="false"
      :warehouse-order-code="order.code"
      :print-gate="printGate"
    />

    <ConfirmDialog
      v-model:show="confirmDialog"
      :title="order.state === 'in transit' ? 'Potvrdit příjezd zboží' : 'Potvrdit příjemku'"
      @confirm="onConfirmDialog"
    >
      <div v-if="order.state === 'in transit'" class="flex flex-col gap-4">
        <span>
          Příjemka bude označena jako <InboundWarehouseOrderStateBadge state="draft" /> a vytvoří se
          položky na zvoleném příjmovém místě.
        </span>
        <ReceivingLocationSelect v-model="arrivalLocationCode" />
      </div>
      <span v-else>
        Příjemka bude označena jako <InboundWarehouseOrderStateBadge state="pending" /> a pracovník
        na příjmu může začít s přesunem zboží. Po tomto kroku již nebude možné příjemku upravovat.
      </span>
    </ConfirmDialog>
    <AuditLogDialog
      v-model:show="auditDialog"
      source="warehouse-inbound-order"
      :code="order.code"
      title="Historie stavu příjemky"
    />

    <WorkflowActionBar v-if="workflowLabel" :label="workflowLabel" class="mt-auto">
      <q-btn
        v-if="order.state === 'in transit'"
        unelevated
        color="positive"
        icon="sym_o_delivery_truck_speed"
        label="potvrdit příjezd"
        data-test="cta-arrival"
        @click="confirmDialog = true"
      />
      <div v-else>
        <q-btn
          unelevated
          color="positive"
          icon="sym_o_order_approve"
          label="potvrdit"
          data-test="cta-confirm"
          :disable="itemsWithoutWeight.length > 0"
          @click="confirmDialog = true"
        />
        <q-tooltip v-if="itemsWithoutWeight.length > 0" :offset="[0, 10]">
          Doplňte hmotnost u položek: {{ itemsWithoutWeight.join(', ') }}
        </q-tooltip>
      </div>
    </WorkflowActionBar>
  </div>
</template>

<script setup lang="ts">
import DocumentHeaderActions from '@/components/document/DocumentHeaderActions.vue'
import WorkflowActionBar from '@/components/document/WorkflowActionBar.vue'
import PrintRecordMenu from '@/components/PrintRecordMenu.vue'
import { parentOrderPartner, parentOrderPartnerLabel } from '@/utils/parent-order'
import {
  type BatchSchema,
  type InboundWarehouseOrderSchema,
  warehouseApiRoutesWarehouseDissolveInboundWarehouseOrderItem,
  warehouseApiRoutesWarehouseGetInboundWarehouseOrder,
  warehouseApiRoutesWarehousePutawayInboundWarehouseOrderItem,
  warehouseApiRoutesWarehouseRemoveFromOrderToCreditNote,
  warehouseApiRoutesWarehouseTrackInboundWarehouseOrderItem,
  warehouseApiRoutesWarehouseTransitionInboundWarehouseOrder,
  type LabelGate,
  type WarehouseItemSchema,
  type WarehouseLocationSchema,
} from '@/client'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import CopyToClipBoardButton from '@/components/CopyToClipBoardButton.vue'
import CustomerCard from '@/components/customer/CustomerCard.vue'
import ForegroundPanel from '@/components/ForegroundPanel.vue'
import LinkedEntitiesCard from '@/components/order/LinkedEntitiesCard.vue'
import OrderProgress from '@/components/OrderProgress.vue'
import ReturnedItemScanDialog from '@/components/putaway/ReturnedItemScanDialog.vue'
import InboundWarehouseOrderItemsList from '@/components/putaway/InboundWarehouseOrderItemsList.vue'
import InboundWarehouseOrderStateBadge from '@/components/putaway/InboundWarehouseOrderStateBadge.vue'
import InboundWarehouseOrderTimeline from '@/components/putaway/InboundWarehouseOrderTimeline.vue'
import type { TrackingType } from '@/components/putaway/InboundWarehouseOrderTrackDialog.vue'
import ReceivingLocationSelect from '@/components/selects/ReceivingLocationSelect.vue'
import AuditLogDialog from '@/components/warehouse/AuditLogDialog.vue'
import MobileInboundOrderDetail from '@/components/mobile/MobileInboundOrderDetail.vue'
import { emptyItemsLabel } from '@/utils/empty-items-label'
import { useApi } from '@/composables/use-api'
import { useAppSettings } from '@/composables/use-app-settings'
import { getInboundWarehouseOrderStep } from '@/constants/inbound-warehouse-order'
import { useQuasar } from 'quasar'
import { computed, ref } from 'vue'

const props = defineProps<{ code: string }>()

const { onResponse } = useApi()
const { scannerMode } = useAppSettings()
const $q = useQuasar()

const scanDialog = ref(false)
// receipt of goods taken back from a customer: the shipped items can be scanned back in
// receipts of production requests are labelled apart from the regular ones
const printGate = computed<LabelGate>(() =>
  order.value?.order.type === 'Manufacturing' ? 'production_receipt' : 'goods_receipt',
)
const isReturnReceipt = computed(() => order.value?.order.type === 'Outbound')
const showPending = ref(true)
const showDone = ref(true)

const response = await warehouseApiRoutesWarehouseGetInboundWarehouseOrder({
  path: { code: props.code },
})
const data = onResponse(response)

const order = ref<InboundWarehouseOrderSchema>()
if (data) {
  order.value = data.data
}

const pendingOrderItems = computed(() =>
  (order.value?.order_items ?? []).filter((item) => item.pending),
)

const todoItems = computed(() => pendingOrderItems.value)

const hasItems = computed(() => (order.value?.order_items.length ?? 0) > 0)

const doneItems = computed(() => (order.value?.order_items ?? []).filter((item) => !item.pending))

const step = computed(() => getInboundWarehouseOrderStep(order.value))

const workflowLabel = computed(() => {
  if (order.value?.state === 'in transit') return 'Zboží je na cestě'
  if (step.value === 1) return 'Připraveno k potvrzení příjmu'
  return undefined
})
const arrivalLocationCode = ref<string>()

const updateOrderItems = async (
  orderItemId: number,
  toBeAdded: WarehouseItemSchema[],
  batch: BatchSchema | undefined,
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  _trackingType: TrackingType,
) => {
  if (!order.value) {
    return
  }

  // Attach batch to all items if provided
  const itemsWithBatch = toBeAdded.map((item) => ({
    ...item,
    batch: batch
      ? {
          id: batch.id,
          primary_barcode: batch.primary_barcode,
          description: batch.description,
          created: batch.created,
          changed: batch.changed,
        }
      : null,
  }))

  const response = await warehouseApiRoutesWarehouseTrackInboundWarehouseOrderItem({
    path: {
      code: order.value.code,
      item_id: orderItemId,
    },
    body: {
      to_be_added: itemsWithBatch,
    },
  })
  const data = onResponse(response)
  if (data) {
    order.value = data.data
  }
}

const confirmDialog = ref(false)
const itemsWithoutWeight = computed(() => [
  ...new Set(
    (order.value?.order_items ?? [])
      .filter((item) => item.product.unit_weight <= 0)
      .map((item) => item.product.code),
  ),
])
const auditDialog = ref(false)
const transitionOrder = async (locationCode: string | undefined = undefined) => {
  if (!order.value) {
    return
  }

  if (order.value.state === 'in transit' && !locationCode) {
    $q.notify({
      type: 'negative',
      message: 'Vyberte příjmové místo',
    })
    return
  }

  const data = onResponse(
    await warehouseApiRoutesWarehouseTransitionInboundWarehouseOrder({
      path: { code: order.value.code },
      body: {
        location_code: locationCode,
      },
    }),
  )
  if (data) {
    order.value = data.data
  }
  $q.notify({
    type: 'positive',
    message: 'Nový stav zaznamenán',
    caption: `Příjemka ${order.value.code}`,
  })
  if (order.value.state === 'pending') {
    $q.notify({
      type: 'positive',
      message: 'Průměrné nákupní ceny položek byly aktualizovány',
      caption: `Příjemka ${order.value.code}`,
      timeout: 5000,
    })
  }
}

const onConfirmDialog = async () => {
  if (order.value?.state === 'in transit') {
    await transitionOrder(arrivalLocationCode.value)
    return
  }

  await transitionOrder()
}

const dissolveItem = async (itemId: number) => {
  if (!order.value) {
    return
  }
  const data = onResponse(
    await warehouseApiRoutesWarehouseDissolveInboundWarehouseOrderItem({
      path: {
        code: order.value.code,
        item_id: itemId,
      },
    }),
  )
  if (data) {
    order.value = data.data
  }
}

const removeItem = async (itemId: number, amount: number) => {
  if (!order.value) {
    return
  }
  const data = onResponse(
    await warehouseApiRoutesWarehouseRemoveFromOrderToCreditNote({
      path: {
        code: order.value.code,
      },
      body: {
        item_id: itemId,
        amount: amount,
      },
    }),
  )
  if (data) {
    order.value = data.data
  }
  $q.notify({
    type: 'positive',
    message: `${amount} MJ odstraněno z příjemky`,
    caption: `Evidováno v dobropisu ${order.value.credit_note?.code ?? 'N/A'}`,
  })
}

const moveItem = async (itemCode: number, location: WarehouseLocationSchema) => {
  if (!order.value) {
    return
  }
  const data = onResponse(
    await warehouseApiRoutesWarehousePutawayInboundWarehouseOrderItem({
      path: {
        code: order.value.code,
        item_id: itemCode,
      },
      body: {
        new_location_code: location.code,
      },
    }),
  )
  if (data) {
    order.value = data.data
  }
  $q.notify({
    type: 'positive',
    message: `Položka úspěšně přesunuta`,
    caption: `'${itemCode}' se nyní nachází na skladovém místě ${location.code}`,
  })
}

const fetchOrder = async () => {
  if (!order.value) return
  const res = await warehouseApiRoutesWarehouseGetInboundWarehouseOrder({
    path: { code: order.value.code },
  })
  const data = onResponse(res)
  if (data) {
    order.value = data.data
  }
}
</script>

<style lang="scss" scoped></style>
