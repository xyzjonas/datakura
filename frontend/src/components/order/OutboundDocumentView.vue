<template>
  <div v-if="order" class="w-full flex flex-col gap-5">
    <div class="flex justify-between">
      <q-breadcrumbs class="mb-5">
        <q-breadcrumbs-el label="Home" :to="{ name: 'home' }" />
        <q-breadcrumbs-el
          v-if="isCalculation"
          label="Nabídky"
          :to="{ name: 'outboundCalculations' }"
        />
        <q-breadcrumbs-el
          v-else
          label="Přijaté Objednávky"
          :to="{ name: 'orders', query: { tab: 'outbound' } }"
        />
        <q-breadcrumbs-el :label="order.code" />
      </q-breadcrumbs>
      <q-btn flat dense color="primary" icon="sym_o_query_stats" @click="auditDialog = true">
        <q-tooltip :offset="[0, 10]">Zobrazit historii</q-tooltip>
      </q-btn>
    </div>

    <div class="mb-2 flex justify-between items-center">
      <div class="flex gap-2 items-center">
        <div>
          <span class="text-gray-5 flex items-center gap-1">{{
            isCalculation ? 'NABÍDKA' : 'PŘIJATÁ OBJEDNÁVKA'
          }}</span>
          <h1 class="h1 mb-1">{{ order.code }}</h1>
          <div class="flex items-center gap-1">
            <h5>{{ order.code }}</h5>
            <CopyToClipBoardButton v-if="order.code" :text="order.code" />
          </div>
          <router-link
            v-if="linkedCalculationCode"
            :to="{ name: 'outboundCalculationDetail', params: { code: linkedCalculationCode } }"
            class="link text-sm flex items-center gap-1"
            data-test="calculation-code"
          >
            <q-icon name="sym_o_calculate" />
            Nabídka {{ linkedCalculationCode }}
          </router-link>
          <router-link
            v-if="linkedOrderCode"
            :to="{ name: 'outboundOrderDetail', params: { code: linkedOrderCode } }"
            class="link text-sm flex items-center gap-1"
            data-test="order-code"
          >
            <q-icon name="sym_o_receipt" />
            Objednávka {{ linkedOrderCode }}
          </router-link>
        </div>
        <OutboundOrderStateBadge :state="order.state" />
        <QuickSellBadge v-if="'is_quick' in order && order.is_quick" class="ml-1" />
      </div>
      <DocumentHeaderActions>
        <template #print>
          <PrintRecordMenu
            :record-code="order.code"
            :documents="printDocuments"
          />
        </template>
        <template #edit>
          <q-btn
            v-if="isEditable"
            unelevated
            color="primary"
            icon="edit"
            label="upravit"
            @click="editOrderDialog = true"
          />
        </template>
        <template #more>
          <OutboundCalculationMenu
            v-if="calculation"
            v-model:calculation="calculation"
            :editable="isEditable"
            :duplicating="duplicating"
            @duplicate="duplicateOrder"
          />
          <OutboundOrderMenu
            v-else-if="orderDocument"
            v-model:order="orderDocument"
            :editable="isEditable"
            :duplicating="duplicating"
            @duplicate="duplicateOrder"
          />
        </template>
      </DocumentHeaderActions>
    </div>

    <div class="flex gap-5">
      <OutboundOrderDetailsListCard :order="order" class="flex-[2]" />
      <CustomerCard
        :customer="order.customer"
        v-model:contact="contact"
        :editable-contact="isEditable"
        title="ODBĚRATEL"
        class="flex-1"
      />
      <LinkedEntitiesCard
        v-if="orderDocument"
        :show-inbound-warehouse-orders="!!orderDocument.return_warehouse_orders?.length"
        :inbound-warehouse-orders="orderDocument.return_warehouse_orders"
        show-outbound-warehouse-orders
        :outbound-warehouse-orders="orderDocument.warehouse_orders"
        :manufacturing-order-codes="orderDocument.manufacturing_order_codes"
        show-invoice
        :invoice="orderDocument.invoice"
        :attachments-kind="kind === 'order' ? 'outbound' : undefined"
        :attachments-order-code="orderDocument.code"
        :show-credit-note="!!orderDocument.credit_notes?.length"
        :credit-notes="orderDocument.credit_notes"
        class="flex-1"
      />
    </div>

    <ShippingCard
      v-if="orderDocument"
      :shipping="orderDocument.shipping"
      :weight="orderDocument.total_weight ?? 0"
      :editable="orderDocument.state !== 'cancelled'"
      @edit="openShippingDialog"
    />

    <CommentCard v-if="order.note">{{ order.note }}</CommentCard>

    <OutboundOrderTimeline v-if="orderDocument" :order="orderDocument" />

    <OrderItemsHeader
      :title="isCalculation ? 'Položky nabídky' : 'Položky objednávky'"
      :disabled="!isEditable"
      @add="addItemDialog = true"
    >
      <template #before-add>
        <BulkOriginCountryButton
          :disabled="!isEditable || !order.items?.length"
          @click="originCountryDialog = true"
        />
        <OutboundReturnToggleButton v-if="!isCalculation" :disabled="!canReturn" />
      </template>
      <OrderTotalsHeader :order="order" />
      <OutboundReturnBar
        :value="returnValue"
        :currency="order.document_currency"
        v-model:print="printReturnReceipt"
        :loading="applyingReturn"
        @apply="applyReturn"
      />
    </OrderItemsHeader>

    <BulkOriginCountryDialog
      v-model="originCountryDialog"
      description="Požadovaná země původu zboží na všech položkách najednou."
      @apply="setOriginCountry"
    />

    <q-banner
      v-if="missingOwnCodeCount"
      rounded
      class="bg-light-red text-red"
      data-test="missing-own-codes-banner"
    >
      <template #avatar><q-icon name="sym_o_error" color="negative" /></template>
      Zákazník objednává podle vlastních kódů. Chybí kód u {{ missingOwnCodeCount }} položek -
      objednávku nelze potvrdit.
    </q-banner>

    <MinimumProfitBanner
      v-if="minimumMarkupPercent > 0"
      :item-count="itemsBelowMinimum.length"
      :order-below="orderBelowMinimum"
      :minimum-markup-percent="minimumMarkupPercent"
      :document-label="isCalculation ? 'nabídky' : 'objednávky'"
    />

    <OutboundOrderProductsList
      v-model:items="order.items"
      :currency="order.document_currency"
      :base-currency="order.currency"
      :exchange-rate="order.exchange_rate"
      :readonly="!isEditable"
      :order-code="order.code"
      :customer-code="order.customer.code"
      :requires-own-codes="requiresOwnCodes"
      @remove-item="removeItem"
      @reorder-item="reorderItem"
      @add-item="addItemDialog = true"
    />

    <OutboundOrderItemUpsertDialog
      ref="addItemDialogComponent"
      v-model:show="addItemDialog"
      @save="addItem"
      :currency="order.document_currency"
      :base-currency="order.currency"
      :exchange-rate="order.exchange_rate"
      :customer-code="order.customer.code"
      :requires-own-codes="requiresOwnCodes"
    />

    <OutboundOrderUpdateOrCreateDialog
      v-model:show="editOrderDialog"
      :order-out="order"
      submit-label="uložit"
      :title="isCalculation ? 'Upravit nabídku' : 'Upravit objednávku'"
      @create-order="updateOrder"
    />

    <ShippingUpsertDialog
      v-if="orderDocument"
      v-model:show="shippingDialog"
      v-model="shippingForm"
      :weight="orderDocument.total_weight ?? 0"
      :contact="contact"
      :loading="savingShipping"
      @submit="saveShipping"
    />

    <AuditLogDialog
      v-model:show="auditDialog"
      :source="isCalculation ? 'outbound-calculation' : 'outbound-order'"
      :code="order.code"
      :title="isCalculation ? 'Historie změn nabídky' : 'Historie změn objednávky'"
    />

    <WorkflowActionBar v-if="workflowLabel" :label="workflowLabel" class="mt-auto">
      <OutboundCalculationCta v-if="calculation" :calculation="calculation" />
      <OutboundOrderCta v-else-if="orderDocument" v-model:order="orderDocument" />
    </WorkflowActionBar>
  </div>
  <ForegroundPanel v-else class="grid justify-center w-full content-center text-center">
    <span class="text-5xl text-gray-5">404</span>
    <span class="text-lg text-gray-5">
      {{ isCalculation ? 'NABÍDKA NENALEZENA' : 'OBJEDNÁVKA NENALEZENA' }}
    </span>
  </ForegroundPanel>
</template>

<script setup lang="ts">
import DocumentHeaderActions from '@/components/document/DocumentHeaderActions.vue'
import WorkflowActionBar from '@/components/document/WorkflowActionBar.vue'
import PrintRecordMenu from '@/components/PrintRecordMenu.vue'
import {
  warehouseApiRoutesOutboundOrdersReturnGoodsOfOutboundOrder,
  warehouseApiRoutesOutboundOrdersUpsertOutboundOrderShipping,
  type OutboundCalculationCreateOrUpdateSchema,
  type OutboundCalculationSchema,
  type OutboundOrderItemCreateSchema,
  type OutboundOrderSchema,
  type OutboundOrderShippingUpsertSchema,
} from '@/client'
import CommentCard from '@/components/CommentCard.vue'
import CopyToClipBoardButton from '@/components/CopyToClipBoardButton.vue'
import MinimumProfitBanner from '@/components/order/MinimumProfitBanner.vue'
import { loadMinimumMarkupPercent, useMinimumProfit } from '@/composables/use-minimum-profit'
import { calculateOrderMargin } from '@/utils/margin'
import { isBelowMinimumProfit, itemsBelowMinimumProfit } from '@/utils/minimum-profit'
import { itemsMissingOwnCode } from '@/utils/own-codes'
import CustomerCard from '@/components/customer/CustomerCard.vue'
import ForegroundPanel from '@/components/ForegroundPanel.vue'
import LinkedEntitiesCard from '@/components/order/LinkedEntitiesCard.vue'
import OutboundOrderItemUpsertDialog from '@/components/order/OutboundOrderItemUpsertDialog.vue'
import BulkOriginCountryButton from '@/components/order/BulkOriginCountryButton.vue'
import BulkOriginCountryDialog from '@/components/order/BulkOriginCountryDialog.vue'
import OrderItemsHeader from '@/components/order/OrderItemsHeader.vue'
import OrderTotalsHeader from '@/components/order/OrderTotalsHeader.vue'
import OutboundReturnBar from '@/components/order/OutboundReturnBar.vue'
import OutboundReturnToggleButton from '@/components/order/OutboundReturnToggleButton.vue'
import OutboundCalculationCta from '@/components/order/OutboundCalculationCta.vue'
import OutboundCalculationMenu from '@/components/order/OutboundCalculationMenu.vue'
import OutboundOrderCta from '@/components/order/OutboundOrderCta.vue'
import OutboundOrderMenu from '@/components/order/OutboundOrderMenu.vue'
import OutboundOrderDetailsListCard from '@/components/order/OutboundOrderDetailsListCard.vue'
import OutboundOrderProductsList from '@/components/order/OutboundOrderProductsList.vue'
import OutboundOrderStateBadge from '@/components/order/OutboundOrderStateBadge.vue'
import QuickSellBadge from '@/components/QuickSellBadge.vue'
import ShippingCard from '@/components/order/ShippingCard.vue'
import ShippingUpsertDialog from '@/components/order/ShippingUpsertDialog.vue'
import OutboundOrderTimeline from '@/components/order/OutboundOrderTimeline.vue'
import OutboundOrderUpdateOrCreateDialog from '@/components/order/OutboundOrderUpdateOrCreateDialog.vue'
import AuditLogDialog from '@/components/warehouse/AuditLogDialog.vue'
import { useApi } from '@/composables/use-api'
import { useAppRouter } from '@/composables/use-app-router'
import {
  provideReturnSelection,
  RETURNABLE_ORDER_STATES,
  returnableAmount,
} from '@/composables/use-return-selection'
import {
  provideOutboundDocumentKind,
  provideRequiresOriginCountry,
  useOutboundDocumentApi,
  type OutboundDocument,
  type OutboundDocumentKind,
} from '@/composables/use-outbound-document-api'
import { contactFullName } from '@/utils/contact-name'
import {
  OUTBOUND_CALCULATION_PRINT_DOCUMENTS,
  OUTBOUND_ORDER_PRINT_DOCUMENTS,
} from '@/utils/outbound-print-documents'
import {
  emptyShippingForm,
  shippingFormFromShipping,
  type ShippingForm,
} from '@/utils/shipping-form'
import { useQuasar } from 'quasar'
import { computed, ref } from 'vue'

/**
 * Detail of an outbound order or calculation. They are 1:1 the same page, only
 * calculations have no timeline, warehouse orders nor invoice and different actions.
 */
const props = defineProps<{ code: string; kind: OutboundDocumentKind }>()
const order = ref<OutboundDocument>()

const $q = useQuasar()
const { onResponse } = useApi()
const api = useOutboundDocumentApi(() => props.kind)
provideOutboundDocumentKind(props.kind)
provideRequiresOriginCountry(() => order.value?.customer.requires_origin_country ?? false)
const isCalculation = computed(() => props.kind === 'calculation')

const returnSelection = provideReturnSelection()

// kind specific views of the very same ref
const calculation = computed<OutboundCalculationSchema | undefined>({
  get: () => (isCalculation.value ? (order.value as OutboundCalculationSchema) : undefined),
  set: (value) => (order.value = value),
})
const orderDocument = computed<OutboundOrderSchema | undefined>({
  get: () => (isCalculation.value ? undefined : (order.value as OutboundOrderSchema)),
  set: (value) => (order.value = value),
})
const linkedCalculationCode = computed(() => orderDocument.value?.calculation_code)

const printDocuments = computed(() =>
  isCalculation.value ? OUTBOUND_CALCULATION_PRINT_DOCUMENTS : OUTBOUND_ORDER_PRINT_DOCUMENTS,
)
const linkedOrderCode = computed(() => calculation.value?.order_code)

const response = await api.get(props.code)
const data = onResponse(response)
if (data) {
  order.value = data.data
}

const FINISHED_ORDER_STATES = [
  'cancelled',
  'completed',
  'invoiced',
  'waiting_for_payment',
  'completed_paid',
]
const isEditable = computed(() => {
  if (!order.value) {
    return false
  }
  return isCalculation.value
    ? order.value.state === 'open'
    : !FINISHED_ORDER_STATES.includes(order.value.state)
})

// customer ordering by own codes: all items need them (orders and calculations alike)
// the pending workflow step - quote: create the order, order: confirm it
const workflowLabel = computed(() => {
  if (calculation.value?.state === 'open') return 'Připraveno k vytvoření objednávky'
  if (orderDocument.value?.state === 'submitted') return 'Připraveno k potvrzení a posunu'
  return undefined
})

const requiresOwnCodes = computed(() => !!order.value?.customer.requires_own_codes)
const missingOwnCodeCount = computed(() =>
  order.value && requiresOwnCodes.value ? itemsMissingOwnCode(order.value).length : 0,
)

// profit guard: items / the whole order below the configured minimum profit
const { minimumMarkupPercent } = useMinimumProfit()
loadMinimumMarkupPercent().catch(() => undefined)
const itemsBelowMinimum = computed(() =>
  itemsBelowMinimumProfit(order.value?.items, minimumMarkupPercent.value),
)
const orderBelowMinimum = computed(() => {
  const margin = calculateOrderMargin(order.value?.items)
  return (
    !!margin &&
    isBelowMinimumProfit(margin.sellingValue, margin.purchaseValue, minimumMarkupPercent.value)
  )
})

// "vratka": goods of a sent order can be taken back, any amount of any (sold) row
const canReturn = computed(
  () =>
    !isCalculation.value &&
    RETURNABLE_ORDER_STATES.includes(order.value?.state ?? '') &&
    !!order.value?.items?.some((item) => returnableAmount(item) > 0),
)
const returnValue = computed(() =>
  returnSelection.lines.value.reduce((sum, line) => {
    const item = order.value?.items?.find((row) => row.index === line.item_index)
    return sum + line.amount * Number(item?.document_unit_price ?? 0)
  }, 0),
)
const applyingReturn = ref(false)
const printReturnReceipt = ref<boolean | null>(null)
const applyReturn = async () => {
  if (!orderDocument.value || !returnSelection.count.value) {
    return
  }
  applyingReturn.value = true
  try {
    const data = onResponse(
      await warehouseApiRoutesOutboundOrdersReturnGoodsOfOutboundOrder({
        path: { order_code: orderDocument.value.code },
        body: { items: returnSelection.lines.value, print: printReturnReceipt.value },
      }),
    )
    if (data) {
      order.value = data.data
      returnSelection.reset()
      $q.notify({
        type: 'positive',
        message: orderDocument.value?.invoice
          ? 'Vratka přijata - vytvořena příjemka a dobropis'
          : 'Vratka přijata - vytvořena příjemka',
      })
      if (data.data.print_warning) $q.notify({ type: 'warning', message: data.data.print_warning })
    }
  } finally {
    applyingReturn.value = false
  }
}

const addItemDialog = ref(false)
const addItemDialogComponent = ref<InstanceType<typeof OutboundOrderItemUpsertDialog>>()
const addItem = async (item: OutboundOrderItemCreateSchema, keepOpen = false) => {
  if (!order.value) {
    return
  }
  const addResponse = await api.addItem(order.value.code, item)
  const itemData = onResponse(addResponse)

  if (itemData) {
    order.value.items?.push(itemData.data)
    if (addItemDialogComponent.value) {
      addItemDialogComponent.value.reset(!keepOpen)
    }
  }
}

const removeItem = async (item_index: number) => {
  if (!order.value) {
    return
  }
  const data = onResponse(await api.removeItem(order.value.code, item_index))
  if (data) {
    order.value = data.data
  }
}

const originCountryDialog = ref(false)

const setOriginCountry = async (country: string | null) => {
  if (!order.value) {
    return
  }
  const data = onResponse(await api.setOriginCountry(order.value.code, country))
  if (data) {
    order.value = data.data
    $q.notify({
      type: 'positive',
      message: country ? 'Země původu nastavena na všech položkách' : 'Země původu odstraněna',
    })
  }
}

const reorderItem = async (itemIndex: number, newIndex: number) => {
  if (!order.value) {
    return
  }
  const data = onResponse(await api.reorderItem(order.value.code, itemIndex, newIndex))
  if (data) {
    order.value = data.data
  }
}

const editOrderDialog = ref(false)
const updateOrder = async (body: OutboundCalculationCreateOrUpdateSchema): Promise<boolean> => {
  if (!order.value) {
    return false
  }
  const data = onResponse(await api.update(order.value.code, body))
  if (data) {
    order.value = data.data
    editOrderDialog.value = false
  }
  return !!data
}

const contact = computed({
  get: () => order.value?.contact ?? null,
  set: async (newContact) => {
    if (!order.value || newContact?.id === order.value.contact?.id) {
      return
    }
    const saved = await updateOrder({
      document_currency: order.value.document_currency,
      customer_code: order.value.customer.code,
      customer_name: order.value.customer.name,
      external_code: order.value.external_code,
      description: order.value.description,
      note: order.value.note,
      requested_delivery_date: order.value.requested_delivery_date,
      contact_id: newContact?.id ?? null,
    })
    if (saved) {
      $q.notify({
        type: 'positive',
        message: newContact
          ? `Kontakt změněn: ${contactFullName(newContact)}`
          : 'Kontakt odebrán z objednávky',
      })
    }
  },
})

// every order has a shipping (possibly empty), orders only; it always comes back as part of the (refreshed) order, so
// a contact change - which rewrites the shipping address on the backend - shows up right away
const shippingDialog = ref(false)
const savingShipping = ref(false)
const shippingForm = ref<ShippingForm>(emptyShippingForm())

const openShippingDialog = () => {
  if (!orderDocument.value) {
    return
  }
  shippingForm.value = shippingFormFromShipping(orderDocument.value.shipping)
  shippingDialog.value = true
}

const saveShipping = async (body: OutboundOrderShippingUpsertSchema) => {
  if (!orderDocument.value) {
    return
  }
  savingShipping.value = true
  try {
    const data = onResponse(
      await warehouseApiRoutesOutboundOrdersUpsertOutboundOrderShipping({
        path: { order_code: orderDocument.value.code },
        body,
      }),
    )
    if (data) {
      order.value = data.data
      shippingDialog.value = false
    }
  } finally {
    savingShipping.value = false
  }
}

const auditDialog = ref(false)

const { goToOrderOut, goToCalculation } = useAppRouter()
const duplicating = ref(false)
const duplicateOrder = async () => {
  if (!order.value) return
  duplicating.value = true
  try {
    const data = onResponse(await api.duplicate(order.value.code))
    if (data) {
      ;(isCalculation.value ? goToCalculation : goToOrderOut)(data.data.code)
    }
  } finally {
    duplicating.value = false
  }
}
</script>
