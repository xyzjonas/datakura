<template>
  <div v-if="order" class="w-full flex flex-col gap-5">
    <div class="flex justify-between">
      <q-breadcrumbs class="mb-5">
        <q-breadcrumbs-el label="Home" :to="{ name: 'home' }" />
        <q-breadcrumbs-el
          label="Vydané Objednávky"
          :to="{ name: 'orders', query: { tab: 'inbound' } }"
        />
        <q-breadcrumbs-el :label="order.code" />
      </q-breadcrumbs>
      <q-btn flat dense color="primary" icon="sym_o_query_stats" @click="auditDialog = true">
        <q-tooltip :offset="[0, 10]">Zobrazit historii</q-tooltip>
      </q-btn>
    </div>

    <div class="mb-2 flex justify-between items-start md:items-center flex-col md:flex-row gap-5">
      <div class="flex gap-2 items-center">
        <div>
          <span class="text-gray-5 flex items-center gap-1">VYDANÁ OBJEDNÁVKA</span>
          <h1 class="h1 mb-1">{{ order.code }}</h1>
          <div class="flex items-center gap-1">
            <h5>{{ order.code }}</h5>
            <CopyToClipBoardButton v-if="order.code" :text="order.code" />
          </div>
        </div>
        <InboundOrderStateBadge :state="order.state" />
      </div>
      <DocumentHeaderActions>
        <template #print>
          <PrintRecordMenu
            v-if="receiptDocuments.length"
            :record-code="order.code"
            :documents="receiptDocuments"
          />
        </template>
        <template #edit>
          <q-btn
            v-if="isInboundOrderEditable(order)"
            unelevated
            color="primary"
            icon="edit"
            label="upravit"
            @click="editOrderDialog = true"
          />
        </template>
        <template #more>
          <DocumentActionsMenu>
            <DocumentMenuItem
              icon="sym_o_content_copy"
              label="Duplikovat"
              :disable="duplicating"
              data-test="duplicate"
              @click="duplicateOrder"
            />
            <OrderFileMenuItems kind="inbound_order" :code="order.code" />
            <template v-if="order.state !== 'cancelled'" #danger>
              <DocumentMenuItem
                danger
                icon="sym_o_close"
                label="Zrušit"
                data-test="cancel-order"
                @click="cancelDialog = true"
              />
            </template>
          </DocumentActionsMenu>
        </template>
      </DocumentHeaderActions>
    </div>
    <div class="flex gap-5 flex-col md:flex-row">
      <InboundOrderDetailsListCard :order="order" class="flex-1" />
      <CustomerCard :customer="order.supplier" title="DODAVATEL" class="flex-1" />
      <LinkedEntitiesCard
        show-inbound-warehouse-orders
        :inbound-warehouse-orders="order.warehouse_orders"
        show-credit-note
        :credit-notes="order.credit_notes"
        show-invoice
        :invoice="order.invoice"
        attachments-kind="inbound"
        :attachments-order-code="order.code"
        class="flex-1"
      />
    </div>

    <CommentCard v-if="order.note">{{ order.note }}</CommentCard>

    <ForegroundPanel v-if="$q.screen.gt.md">
      <InboundOrderTimeline :state="order.state" />
    </ForegroundPanel>

    <OrderItemsHeader
      title="Položky objednávky"
      :disabled="!isInboundOrderEditable(order)"
      @add="addItemDialog = true"
    >
      <template #before-add>
        <BulkOriginCountryButton
          :disabled="!isInboundOrderEditable(order) || !order.items?.length"
          @click="originCountryDialog = true"
        />
      </template>
      <OrderTotalsHeader :order="order" :show-margin="false" />
    </OrderItemsHeader>

    <BulkOriginCountryDialog
      v-model="originCountryDialog"
      description="Země původu zboží na všech položkách objednávky najednou."
      @apply="setOriginCountry"
    />

    <InboundOrderProductsList
      v-model:items="order.items"
      :currency="order.currency"
      :readonly="!isInboundOrderEditable(order)"
      :order-code="order.code"
      @remove-item="removeItem"
      @reorder-item="reorderItem"
      @add-item="addItemDialog = true"
    />
    <InboundOrderItemUpsertDialog
      ref="addItemDialogComponent"
      v-model:show="addItemDialog"
      @save="addItem"
      :currency="order.currency"
      :supplier-country="order.supplier.state"
    />
    <InboundOrderUpdateOrCreateDialog
      v-model:show="editOrderDialog"
      :order-in="order"
      submit-label="uložit"
      title="Upravit objednávku"
      @create-order="updateOrder"
    />
    <EmailGateDialog
      v-model:show="confirmDialog"
      gate="inbound_order"
      :record-code="order.code"
      @done="confirm"
    >
      <span
        >objednávka přejde do stavu <InboundOrderStateBadge state="submitted" /> a nebude možné ji
        dále editovat!</span
      >
    </EmailGateDialog>
    <ConfirmDialog
      v-model:show="cancelDialog"
      title="Uzavřít vydanou objednávku?"
      @confirm="cancel"
    >
      <span
        >objednávka bude označena jako <InboundOrderStateBadge state="cancelled" /> a bude
        archivována - zmizí z výpisu objednávek.</span
      >
    </ConfirmDialog>
    <InboundOrderPutawayDialog
      v-model:show="createWarehouseOrderDialog"
      v-model:print="printReceipt"
      @confirm="createWarehouseOrder"
    />
    <InvoiceUpsertDialog
      v-model:show="attachInvoiceDialog"
      v-model="invoiceForm"
      :default-customer="selfCustomer"
      :default-supplier="order.supplier"
      lock-customer
      code-generated
      title="Připojit fakturu"
      submit-label="Uložit fakturu"
      :loading="invoiceLoading"
      @submit="attachInvoice"
    />
    <AuditLogDialog
      v-model:show="auditDialog"
      source="inbound-order"
      :code="order.code"
      title="Historie změn objednávky"
    />

    <WorkflowActionBar v-if="workflowStep" :label="workflowStep.label" class="mt-auto">
      <q-btn
        v-if="workflowStep.key === 'inquire'"
        unelevated
        color="positive"
        icon="sym_o_mail"
        label="potvrdit"
        data-test="cta-inquire"
        :disable="order.items?.length === 0"
        @click="confirmDialog = true"
      />
      <q-btn
        v-else-if="workflowStep.key === 'attach-invoice'"
        v-show="isAdmin"
        unelevated
        color="positive"
        label="Připojit fakturu"
        icon="sym_o_receipt_long"
        data-test="cta-attach-invoice"
        @click="attachInvoiceDialog = true"
      />
      <q-btn
        v-else
        unelevated
        color="positive"
        label="vytvořit příjemku"
        icon="sym_o_check"
        data-test="cta-confirm"
        @click="createWarehouseOrderDialog = true"
      />
    </WorkflowActionBar>
  </div>
  <ForegroundPanel v-else class="grid justify-center w-full content-center text-center">
    <span class="text-5xl text-gray-5">404</span>
    <span class="text-lg text-gray-5"> OBJEDNÁVKA NENALEZENA </span>
  </ForegroundPanel>
</template>

<script setup lang="ts">
import { useAuth } from '@/composables/use-auth'
import {
  warehouseApiRoutesInboundOrdersAddItemToInboundOrder,
  warehouseApiRoutesInboundOrdersDuplicateInboundOrder,
  warehouseApiRoutesInboundOrdersGetInboundOrder,
  warehouseApiRoutesInboundOrdersRemoveItemsFromInboundOrder,
  warehouseApiRoutesInboundOrdersReorderItemInInboundOrder,
  warehouseApiRoutesInboundOrdersSetInboundOrderOriginCountry,
  warehouseApiRoutesInboundOrdersTransitionInboundOrder,
  warehouseApiRoutesInboundOrdersUpdateInboundOrder,
  warehouseApiRoutesWarehouseCreateInboundWarehouseOrder,
  type CustomerSchema,
  type GetCustomerResponse,
  type GetInboundOrderResponse,
  type InboundOrderCreateOrUpdateSchema,
  type InboundOrderItemCreateSchema,
  type InboundOrderSchema,
  type InvoiceStoreSchema,
} from '@/client'
import { formDataBodySerializer } from '@/client/client'
import { client } from '@/client/client.gen'
import type { CertificationDraft } from '@/components/certification/certification-upload'
import { useItemCertification } from '@/components/certification/use-item-certification'
import DocumentActionsMenu from '@/components/document/DocumentActionsMenu.vue'
import PrintRecordMenu from '@/components/PrintRecordMenu.vue'
import DocumentHeaderActions from '@/components/document/DocumentHeaderActions.vue'
import DocumentMenuItem from '@/components/document/DocumentMenuItem.vue'
import OrderFileMenuItems from '@/components/order/OrderFileMenuItems.vue'
import WorkflowActionBar from '@/components/document/WorkflowActionBar.vue'
import CommentCard from '@/components/CommentCard.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import EmailGateDialog from '@/components/email/EmailGateDialog.vue'
import CopyToClipBoardButton from '@/components/CopyToClipBoardButton.vue'
import CustomerCard from '@/components/customer/CustomerCard.vue'
import ForegroundPanel from '@/components/ForegroundPanel.vue'
import InboundOrderDetailsListCard from '@/components/order/InboundOrderDetailsListCard.vue'
import InboundOrderProductsList from '@/components/order/InboundOrderProductsList.vue'
import InboundOrderPutawayDialog from '@/components/order/InboundOrderPutawayDialog.vue'
import InboundOrderStateBadge from '@/components/order/InboundOrderStateBadge.vue'
import InboundOrderTimeline from '@/components/order/InboundOrderTimeline.vue'
import InboundOrderUpdateOrCreateDialog from '@/components/order/InboundOrderUpdateOrCreateDialog.vue'
import type { InvoiceUpsertSubmitPayload } from '@/components/order/invoice-upload'
import { toInvoiceMultipartBody } from '@/components/order/invoice-upload'
import InvoiceUpsertDialog from '@/components/order/InvoiceUpsertDialog.vue'
import LinkedEntitiesCard from '@/components/order/LinkedEntitiesCard.vue'
import InboundOrderItemUpsertDialog from '@/components/order/InboundOrderItemUpsertDialog.vue'
import BulkOriginCountryButton from '@/components/order/BulkOriginCountryButton.vue'
import BulkOriginCountryDialog from '@/components/order/BulkOriginCountryDialog.vue'
import OrderItemsHeader from '@/components/order/OrderItemsHeader.vue'
import OrderTotalsHeader from '@/components/order/OrderTotalsHeader.vue'
import AuditLogDialog from '@/components/warehouse/AuditLogDialog.vue'
import { useApi } from '@/composables/use-api'
import { useAppRouter } from '@/composables/use-app-router'
import { getInboundOrderStep, isInboundOrderEditable } from '@/constants/inbound-order'
import { useQuasar } from 'quasar'
import { computed, ref, watch } from 'vue'

const props = defineProps<{ code: string }>()
const order = ref<InboundOrderSchema>()

const receiptDocuments = computed(() =>
  (order.value?.warehouse_order_codes ?? []).map((code) => ({
    target: 'goods_receipt' as const,
    label: `Příjemka ${code}`,
    recordCode: code,
  })),
)

const { onResponse } = useApi()
const { isAdmin } = useAuth()
const attachCertification = useItemCertification()

const response = await warehouseApiRoutesInboundOrdersGetInboundOrder({
  path: { order_code: props.code },
})
const data = onResponse(response)
if (data) {
  order.value = data.data
}

const workflowStep = computed(() => {
  if (!order.value) return undefined
  const step = getInboundOrderStep(order.value)
  if (step === 1) return { key: 'inquire', label: 'Objednávka čeká na odeslání dodavateli' }
  if (step === 2 && !order.value.invoice) {
    return { key: 'attach-invoice', label: 'Čeká se na fakturu od dodavatele' }
  }
  if (step === 2) return { key: 'confirm', label: 'Připraveno k potvrzení a příjmu' }
  return undefined
})

const selfCustomer = ref<CustomerSchema>()

const loadSelfCustomer = async () => {
  const response = await client.get<{ 200: GetCustomerResponse }>({
    security: [
      {
        in: 'cookie',
        name: 'sessionid',
        type: 'apiKey',
      },
    ],
    url: '/api/v1/customers/self',
  })
  const data = onResponse(response)
  if (data?.data) {
    selfCustomer.value = data.data
  }
}

await loadSelfCustomer()

const addItemDialog = ref(false)
const auditDialog = ref(false)
const addItemDialogComponent = ref<InstanceType<typeof InboundOrderItemUpsertDialog>>()
const addItem = async (
  item: InboundOrderItemCreateSchema,
  keepOpen = false,
  certification: CertificationDraft | null = null,
) => {
  if (!order.value) {
    return
  }
  const addResponse = await warehouseApiRoutesInboundOrdersAddItemToInboundOrder({
    path: { order_code: order.value.code },
    body: item,
  })
  const itemData = onResponse(addResponse)

  if (itemData) {
    let created = itemData.data
    created = await attachCertification(order.value.code, created, certification)
    order.value.items?.push(created)
    if (addItemDialogComponent.value) {
      addItemDialogComponent.value.reset(!keepOpen)
    }
  }
}

const removeItem = async (item_index: number) => {
  if (!order.value) {
    return
  }
  const result = await warehouseApiRoutesInboundOrdersRemoveItemsFromInboundOrder({
    path: { order_code: order.value.code, item_index },
  })
  const data = onResponse(result)
  if (data) {
    order.value = data.data
  }
}

const originCountryDialog = ref(false)

const setOriginCountry = async (country: string | null) => {
  if (!order.value) {
    return
  }
  const res = await warehouseApiRoutesInboundOrdersSetInboundOrderOriginCountry({
    path: { order_code: order.value.code },
    body: { country },
  })
  const data = onResponse(res)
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
  const res = await warehouseApiRoutesInboundOrdersReorderItemInInboundOrder({
    path: { order_code: order.value.code, item_index: itemIndex },
    body: { new_index: newIndex },
  })
  const data = onResponse(res)
  if (data) {
    order.value = data.data
  }
}

const editOrderDialog = ref(false)
const updateOrder = async (body: InboundOrderCreateOrUpdateSchema) => {
  if (!order.value) {
    return
  }
  const result = await warehouseApiRoutesInboundOrdersUpdateInboundOrder({
    body: body,
    path: { order_code: order.value.code },
  })
  const data = onResponse(result)
  if (data) {
    order.value = data.data
    editOrderDialog.value = false
  }
}

const confirmDialog = ref(false)
const confirm = async () => {
  if (!order.value) {
    return
  }
  // the dialog has already confirmed the order (and sent the e-mail), just refresh it
  const response = await warehouseApiRoutesInboundOrdersGetInboundOrder({
    path: { order_code: order.value.code },
  })
  const data = onResponse(response)
  if (data) {
    order.value = data.data
  }
}

const cancelDialog = ref(false)
const cancel = async () => {
  if (!order.value) {
    return
  }
  const response = await warehouseApiRoutesInboundOrdersTransitionInboundOrder({
    path: { order_code: order.value.code },
    body: { action: 'cancel' },
  })
  const data = onResponse(response)
  if (data) {
    order.value = data.data
    cancelDialog.value = false
  }
}

const $q = useQuasar()
const { goToWarehouseOrderIn, goToOrderIn } = useAppRouter()

const duplicating = ref(false)
const duplicateOrder = async () => {
  if (!order.value) return
  duplicating.value = true
  try {
    const result = await warehouseApiRoutesInboundOrdersDuplicateInboundOrder({
      path: { order_code: order.value.code },
    })
    const data = onResponse(result)
    if (data) {
      goToOrderIn(data.data.code)
    }
  } finally {
    duplicating.value = false
  }
}
const createWarehouseOrderDialog = ref(false)
const printReceipt = ref<boolean | null>(null)
const createWarehouseOrder = async () => {
  if (!order.value) {
    return
  }

  const stateResponse = await warehouseApiRoutesInboundOrdersTransitionInboundOrder({
    path: { order_code: order.value.code },
    body: { action: 'next' },
  })
  const stateData = onResponse(stateResponse)
  if (!stateData?.data) {
    return
  }

  order.value = stateData.data

  const response = await warehouseApiRoutesWarehouseCreateInboundWarehouseOrder({
    body: { purchase_order_code: order.value.code, print: printReceipt.value },
  })
  const data = onResponse(response)
  if (data) {
    createWarehouseOrderDialog.value = false
    if (data.data.print_warning) $q.notify({ type: 'warning', message: data.data.print_warning })
    $q.notify({
      type: 'positive',
      message: `Příjemka úspěšně vytvořena: ${data.data.code}`,
    })
    goToWarehouseOrderIn(data.data.code)
  }
}

const attachInvoiceDialog = ref(false)
const invoiceLoading = ref(false)

const createDefaultInvoiceForm = (): InvoiceStoreSchema => ({
  code: '', // ignored by the API, generated by the system (FP...)
  issued_date: new Date().toISOString().split('T')[0],
  due_date: new Date(Date.now() + 14 * 24 * 60 * 60 * 1000).toISOString().split('T')[0],
  taxable_supply_date: new Date().toISOString().split('T')[0],
  payment_method_name: '',
  currency: order.value?.currency ?? 'CZK',
  customer_code: selfCustomer.value?.code,
  supplier_code: order.value?.supplier.code,
  external_code: undefined,
  paid_date: undefined,
  note: undefined,
})

const invoiceForm = ref<InvoiceStoreSchema>(createDefaultInvoiceForm())

watch(attachInvoiceDialog, (isOpen) => {
  if (isOpen) {
    invoiceForm.value = createDefaultInvoiceForm()
  }
})

const attachInvoice = async (payload: InvoiceUpsertSubmitPayload) => {
  if (!order.value) {
    return
  }

  invoiceLoading.value = true
  try {
    const response = await client.post<{ 200: GetInboundOrderResponse }>({
      ...formDataBodySerializer,
      security: [
        {
          in: 'cookie',
          name: 'sessionid',
          type: 'apiKey',
        },
      ],
      headers: { 'Content-Type': null },
      url: '/api/v1/orders/{order_code}/invoice',
      path: { order_code: order.value.code },
      body: toInvoiceMultipartBody(payload),
    })
    const data = onResponse(response)
    if (data?.data) {
      order.value = data.data
      attachInvoiceDialog.value = false
      $q.notify({
        type: 'positive',
        message: 'Faktura byla připojena k objednávce.',
      })
    }
  } finally {
    invoiceLoading.value = false
  }
}

// const openPdf = async () => {
//   const resonse = await warehouseApiRoutesInboundOrdersGetInboundOrderPdf({
//     path: { order_code: props.code },
//   })
//   if (!resonse.error) {
//     const blobUrl = URL.createObjectURL(resonse.data as unknown as Blob)
//     window.open(blobUrl, '_blank')
//     setTimeout(() => URL.revokeObjectURL(blobUrl), 100)
//   }
// }
</script>

<style lang="scss" scoped></style>
