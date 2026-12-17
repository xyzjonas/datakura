<template>
  <div v-if="invoice" class="flex w-full flex-col gap-3">
    <div class="flex justify-between">
      <q-breadcrumbs>
        <q-breadcrumbs-el label="Home" :to="{ name: 'home' }" />
        <q-breadcrumbs-el label="Faktury" :to="{ name: 'invoices' }" />
        <q-breadcrumbs-el :label="invoice.code" />
      </q-breadcrumbs>
      <q-btn
        flat
        dense
        color="primary"
        icon="sym_o_query_stats"
        data-test="invoice-history-button"
        @click="auditDialog = true"
      >
        <q-tooltip :offset="[0, 10]">Zobrazit historii</q-tooltip>
      </q-btn>
    </div>

    <div class="flex items-center justify-between gap-3">
      <div>
        <span class="flex items-center gap-1 text-muted">FAKTURA</span>
        <h1 class="mb-1 h1 flex items-center gap-2">
          {{ invoice.code }}
          <InvoiceEmailStatusIcon :status="invoice.email_status" />
        </h1>
        <div class="flex flex-wrap items-center gap-2 text-muted">
          <InvoiceStatusBadge :status="invoice.status" />
          <span v-if="invoice.issued_date">{{ invoice.issued_date }}</span>
          <span v-if="invoice.issued_date && invoice.due_date">/</span>
          <span v-if="invoice.due_date">splatnost {{ invoice.due_date }}</span>
        </div>
      </div>
      <DocumentHeaderActions>
        <template #print>
          <PrintDropdownButton
            :items="[
              { label: 'Stáhnout PDF', onClick: openPdf },
              { label: 'Vytisknout', onClick: printPdf },
            ]"
          />
        </template>
        <template #edit>
          <q-btn unelevated color="primary" icon="edit" label="Upravit" @click="openEditDialog" />
        </template>
        <template #more>
          <DocumentActionsMenu>
            <AccountingExportMenuItem
              :fetch-export="exportInvoice"
              :filename="`${invoice.code}.xml`"
            />
            <DocumentMenuItem
              v-if="!invoice.inbound_orders?.length"
              icon="sym_o_forward_to_inbox"
              label="Odeslat e-mailem"
              data-test="invoice-send-email"
              @click="emailDialog = true"
            />
          </DocumentActionsMenu>
        </template>
      </DocumentHeaderActions>
    </div>

    <q-banner
      v-if="invoice.is_manually_edited"
      rounded
      class="bg-amber-1 text-amber-9"
      data-test="manual-edit-banner"
    >
      <template #avatar>
        <q-icon name="sym_o_edit_note" color="warning" />
      </template>
      <div class="font-semibold">Faktura byla ručně upravena</div>
      <div class="text-sm">{{ MANUAL_EDIT_EXPLANATION }}</div>
    </q-banner>

    <PaymentQrWarnings :issues="qrIssues" />

    <div class="flex gap-3">
      <InvoiceDetailsListCard :invoice="invoice" class="flex-[2]" />
      <CustomerCard
        v-if="invoice.customer"
        :customer="invoice.customer"
        title="ODBĚRATEL"
        class="flex-1"
      />
      <ForegroundPanel v-else class="flex flex-1 items-center justify-center text-gray-5">
        Odběratel není vyplněn.
      </ForegroundPanel>
      <CustomerCard
        v-if="invoice.supplier"
        :customer="invoice.supplier"
        title="DODAVATEL"
        class="flex-1"
      />
      <ForegroundPanel v-else class="flex flex-1 items-center justify-center text-gray-5">
        Dodavatel není vyplněn.
      </ForegroundPanel>
    </div>

    <CommentCard v-if="invoice.note" title="Poznámka k faktuře" data-test="invoice-note">{{
      invoice.note
    }}</CommentCard>

    <div class="mt-4 flex items-center justify-between gap-3">
      <div>
        <h2>Položky faktury</h2>
        <div class="mt-1 text-sm text-gray-6">{{ itemsSectionDescription }}</div>
      </div>
    </div>

    <InvoiceItemsTable
      v-if="invoiceDirection === 'outbound' && invoice.items?.length"
      v-model:editing="itemsEditing"
      :items="invoice.items ?? []"
      :currency="invoice.currency"
      :saving="itemsSaving"
      @save="saveItems"
    />

    <div v-else class="flex flex-col gap-3">
      <ForegroundPanel v-for="order in invoiceOrders" :key="order.code" class="overflow-hidden">
        <div class="flex flex-col gap-4 p-4 md:flex-row md:items-start md:justify-between">
          <div>
            <div class="text-xs uppercase tracking-wide text-gray-5">Objednávka</div>
            <div class="mt-2 flex flex-wrap items-center gap-3">
              <button
                class="text-left text-2xl font-semibold text-primary"
                @click="goToOrder(order.code)"
              >
                {{ order.code }}
              </button>
              <component :is="orderStateBadge" :state="order.state" />
            </div>
            <div v-if="order.external_code" class="mt-1 text-sm text-gray-6">
              Číslo objednávky zákazníka: {{ order.external_code }}
            </div>
          </div>

          <div class="text-right">
            <div class="text-xs uppercase tracking-wide text-gray-5">Mezisoučet</div>
            <div class="mt-2 text-2xl font-semibold text-slate-8">
              {{ getOrderTotal(order).toFixed(2) }} {{ invoice.currency }}
            </div>
          </div>
        </div>

        <q-markup-table flat square class="border-t border-[#e8edf2] bg-transparent">
          <thead>
            <tr>
              <th class="text-left">Položka</th>
              <th class="text-right">Množství</th>
              <th class="text-right">Cena / MJ</th>
              <th class="text-right">Celkem</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="item in order.items"
              :key="`${order.code}-${item.index}-${item.product.code}`"
            >
              <td>
                <div class="font-semibold">{{ item.product.name }}</div>
                <div class="text-xs text-gray-5">{{ item.product.code }}</div>
              </td>
              <td class="text-right">{{ item.amount.toFixed(4) }} {{ item.product.unit ?? '' }}</td>
              <td class="text-right">{{ item.unit_price.toFixed(4) }} {{ invoice.currency }}</td>
              <td class="text-right font-semibold">
                {{ item.total_price.toFixed(4) }} {{ invoice.currency }}
              </td>
            </tr>
          </tbody>
        </q-markup-table>
      </ForegroundPanel>
    </div>

    <WorkflowActionBar
      v-if="invoice.status === 'awaiting_confirmation' && invoiceDirection === 'outbound'"
      label="Čeká na potvrzení"
      class="mt-auto"
    >
      <q-btn
        unelevated
        color="primary"
        icon="sym_o_task_alt"
        label="Potvrdit fakturu"
        data-test="cta-confirm"
        @click="openConfirmDialog"
      />
    </WorkflowActionBar>
    <WorkflowActionBar
      v-else-if="invoice.status === 'confirmed'"
      label="Čeká na úhradu"
      class="mt-auto"
    >
      <q-btn
        unelevated
        color="positive"
        icon="sym_o_paid"
        label="Označit jako uhrazeno"
        :loading="markPaidLoading"
        data-test="cta-mark-paid"
        @click="markAsPaid"
      />
    </WorkflowActionBar>
  </div>

  <ForegroundPanel v-else class="grid w-full content-center justify-center text-center">
    <span class="text-5xl text-gray-5">404</span>
    <span class="text-lg text-gray-5">FAKTURA NENALEZENA</span>
  </ForegroundPanel>

  <InvoiceConfirmDialog
    v-model:show="confirmDialog"
    v-model:date="confirmDate"
    @confirm="confirmInvoice"
  />

  <AuditLogDialog
    v-if="invoice"
    v-model:show="auditDialog"
    source="invoice"
    :code="invoice.code"
    title="Historie změn faktury"
  />

  <EmailGateDialog
    v-if="invoice"
    v-model:show="emailDialog"
    gate="invoice"
    :record-code="invoice.code"
    @done="onEmailDispatched"
  />

  <InvoiceUpsertDialog
    v-model:show="editDialog"
    v-model="invoiceForm"
    title="Upravit fakturu"
    submit-label="Uložit změny"
    :loading="editLoading"
    :default-customer="invoice?.customer ?? null"
    :default-supplier="invoice?.supplier ?? null"
    :existing-document="invoice?.document ?? null"
    :require-invoice-file="false"
    @submit="saveInvoice"
  />
</template>

<script setup lang="ts">
import {
  type EmailGateDispatchSchema,
  type GetInvoiceResponse,
  type InvoiceStoreSchema,
  warehouseApiRoutesInvoicesGetInvoice,
  warehouseApiRoutesInvoicesUpdateInvoiceItems,
  warehouseApiRoutesInvoicesExportInvoice,
  warehouseApiRoutesInvoicesGetInvoicePdf,
  warehouseApiRoutesInvoicesGetInvoicePreview,
  type PaymentQrIssueSchema,
  type InvoiceDetailSchema,
  warehouseApiRoutesInvoicesConfirmInvoice,
  warehouseApiRoutesInvoicesMarkInvoicePaid,
} from '@/client'
import { formDataBodySerializer } from '@/client/client'
import { client } from '@/client/client.gen'
import InvoiceConfirmDialog from '@/components/invoice/InvoiceConfirmDialog.vue'
import InvoiceStatusBadge from '@/components/invoice/InvoiceStatusBadge.vue'
import InvoiceEmailStatusIcon from '@/components/invoice/InvoiceEmailStatusIcon.vue'
import InvoiceDetailsListCard from '@/components/invoice/InvoiceDetailsListCard.vue'
import CommentCard from '@/components/CommentCard.vue'
import PaymentQrWarnings from '@/components/invoice/PaymentQrWarnings.vue'
import InvoiceItemsTable from '@/components/invoice/InvoiceItemsTable.vue'
import { MANUAL_EDIT_EXPLANATION } from '@/components/invoice/invoice-manual-edit'
import CustomerCard from '@/components/customer/CustomerCard.vue'
import AccountingExportMenuItem from '@/components/document/AccountingExportMenuItem.vue'
import DocumentActionsMenu from '@/components/document/DocumentActionsMenu.vue'
import DocumentHeaderActions from '@/components/document/DocumentHeaderActions.vue'
import DocumentMenuItem from '@/components/document/DocumentMenuItem.vue'
import WorkflowActionBar from '@/components/document/WorkflowActionBar.vue'
import EmailGateDialog from '@/components/email/EmailGateDialog.vue'
import ForegroundPanel from '@/components/ForegroundPanel.vue'
import InboundOrderStateBadge from '@/components/order/InboundOrderStateBadge.vue'
import type { InvoiceUpsertSubmitPayload } from '@/components/order/invoice-upload'
import { toInvoiceMultipartBody } from '@/components/order/invoice-upload'
import InvoiceUpsertDialog from '@/components/order/InvoiceUpsertDialog.vue'
import OutboundOrderStateBadge from '@/components/order/OutboundOrderStateBadge.vue'
import AuditLogDialog from '@/components/warehouse/AuditLogDialog.vue'
import PrintDropdownButton from '@/components/PrintDropdownButton.vue'
import { useEmailJobWatcher } from '@/composables/use-email-job-watcher'
import { usePrint } from '@/composables/use-print'
import { useApi } from '@/composables/use-api'
import { useAppRouter } from '@/composables/use-app-router'
import { useQuasar } from 'quasar'
import { computed, ref, watch } from 'vue'
import {
  getInvoiceDetailDirection,
  getInvoiceDetailOrders,
  getInvoiceDetailOrderTotal,
  type InvoiceDetailLike,
  type InvoiceDetailOrderLike,
} from './invoice-detail'

const props = defineProps<{ code: string }>()
type InvoiceDetailModel = InvoiceDetailSchema & InvoiceDetailLike

const invoice = ref<InvoiceDetailModel>()
const editDialog = ref(false)
const editLoading = ref(false)
const markPaidLoading = ref(false)
const confirmDialog = ref(false)
const confirmDate = ref('')
const auditDialog = ref(false)
const emailDialog = ref(false)
const itemsEditing = ref(false)
const itemsSaving = ref(false)
const invoiceForm = ref<InvoiceStoreSchema>({
  code: '',
  issued_date: undefined,
  due_date: undefined,
  payment_method_name: undefined,
  bank_account_id: undefined,
  taxable_supply_date: undefined,
  currency: 'CZK',
  external_code: undefined,
  paid_date: undefined,
  note: undefined,
  codes: undefined,
  customer_code: undefined,
  supplier_code: undefined,
})

const { onResponse } = useApi()
const { goToInvoice, goToOrderIn, goToOrderOut } = useAppRouter()
const $q = useQuasar()
const { printRecord } = usePrint()
const { watchEmailJob } = useEmailJobWatcher()

const toInvoiceForm = (currentInvoice?: InvoiceDetailModel): InvoiceStoreSchema => ({
  code: currentInvoice?.code ?? '',
  issued_date: currentInvoice?.issued_date ?? undefined,
  due_date: currentInvoice?.due_date ?? undefined,
  payment_method_name: currentInvoice?.payment_method?.name ?? undefined,
  bank_account_id: currentInvoice?.bank_account?.id ?? undefined,
  taxable_supply_date: currentInvoice?.taxable_supply_date ?? undefined,
  currency: currentInvoice?.currency ?? 'CZK',
  external_code: currentInvoice?.external_code ?? undefined,
  paid_date: currentInvoice?.paid_date ?? undefined,
  note: currentInvoice?.note ?? undefined,
  codes: currentInvoice?.codes ?? undefined,
  customer_code: currentInvoice?.customer?.code,
  supplier_code: currentInvoice?.supplier?.code,
})

const qrIssues = ref<PaymentQrIssueSchema[]>([])

const loadQrIssues = async (invoiceCode: string) => {
  const response = await warehouseApiRoutesInvoicesGetInvoicePreview({
    path: { invoice_code: invoiceCode },
  })
  const data = onResponse(response)
  qrIssues.value = data ? [...data.data.warnings, ...data.data.errors] : []
}

const setInvoice = (nextInvoice?: InvoiceDetailSchema) => {
  invoice.value = nextInvoice as InvoiceDetailModel | undefined
  invoiceForm.value = toInvoiceForm(invoice.value)
  if (nextInvoice) void loadQrIssues(nextInvoice.code)
}

const loadInvoice = async (invoiceCode: string) => {
  const response = await warehouseApiRoutesInvoicesGetInvoice({
    path: { invoice_code: invoiceCode },
  })
  const data = onResponse(response)
  if (data) {
    setInvoice(data.data)
  }
}

// the mail goes out in the background: follow the job, then refresh the e-mail status icon
const onEmailDispatched = async (result: EmailGateDispatchSchema) => {
  if (!result.email) return
  if (result.email.job_id) await watchEmailJob(result.email.job_id)
  await loadInvoice(props.code)
}

watch(
  () => props.code,
  async (invoiceCode) => {
    await loadInvoice(invoiceCode)
  },
  { immediate: true },
)

const invoiceDirection = computed(() => getInvoiceDetailDirection(invoice.value))
const invoiceOrders = computed(() => getInvoiceDetailOrders(invoice.value))
const orderStateBadge = computed(() =>
  invoiceDirection.value === 'outbound' ? OutboundOrderStateBadge : InboundOrderStateBadge,
)
const itemsSectionDescription = computed(() =>
  invoiceDirection.value === 'outbound'
    ? 'Vlastní kopie položek z vydaných objednávek, nezávislá na nich.'
    : 'Seskupeno podle přijaté objednávky.',
)

const getOrderTotal = (order: InvoiceDetailOrderLike) => getInvoiceDetailOrderTotal(order)

const openEditDialog = () => {
  invoiceForm.value = toInvoiceForm(invoice.value)
  editDialog.value = true
}

const goToOrder = (code: string) => {
  if (invoiceDirection.value === 'outbound') {
    goToOrderOut(code)
    return
  }

  goToOrderIn(code)
}

const saveInvoice = async (payload: InvoiceUpsertSubmitPayload) => {
  if (!invoice.value) {
    return
  }

  editLoading.value = true
  try {
    const response = await client.put<{ 200: GetInvoiceResponse }>({
      ...formDataBodySerializer,
      security: [
        {
          in: 'cookie',
          name: 'sessionid',
          type: 'apiKey',
        },
      ],
      headers: { 'Content-Type': null },
      url: '/api/v1/invoices/{invoice_code}',
      path: { invoice_code: invoice.value.code },
      body: toInvoiceMultipartBody(payload),
    })
    const data = onResponse(response)
    if (data?.data) {
      const previousCode = invoice.value.code
      setInvoice(data.data)
      editDialog.value = false
      $q.notify({
        type: 'positive',
        message: 'Faktura byla aktualizována.',
      })
      if (data.data.code !== previousCode) {
        goToInvoice(data.data.code)
      }
    }
  } finally {
    editLoading.value = false
  }
}

const saveItems = async (rows: { id: number; amount: number; unit_price: number }[]) => {
  if (!invoice.value) {
    return
  }

  itemsSaving.value = true
  try {
    const response = await warehouseApiRoutesInvoicesUpdateInvoiceItems({
      path: { invoice_code: invoice.value.code },
      body: { items: rows },
    })
    const data = onResponse(response)
    if (data?.data) {
      setInvoice(data.data)
      itemsEditing.value = false
      $q.notify({
        type: 'positive',
        message: 'Položky faktury byly upraveny.',
      })
    }
  } finally {
    itemsSaving.value = false
  }
}

const today = () => new Date().toISOString().split('T')[0]

const openConfirmDialog = () => {
  confirmDate.value = today()
  confirmDialog.value = true
}

const confirmInvoice = async () => {
  if (!invoice.value || invoice.value.status !== 'awaiting_confirmation') {
    return
  }

  const response = await warehouseApiRoutesInvoicesConfirmInvoice({
    path: { invoice_code: invoice.value.code },
    body: { taxable_supply_date: confirmDate.value },
  })
  const data = onResponse(response)
  if (data?.data) {
    setInvoice(data.data)
    $q.notify({ type: 'positive', message: 'Faktura byla potvrzena.' })
  }
}

const markAsPaid = async () => {
  if (!invoice.value || invoice.value.status !== 'confirmed') {
    return
  }

  markPaidLoading.value = true
  try {
    const response = await warehouseApiRoutesInvoicesMarkInvoicePaid({
      path: { invoice_code: invoice.value.code },
      body: { paid_date: today() },
    })
    const data = onResponse(response)
    if (data?.data) {
      setInvoice(data.data)
      $q.notify({
        type: 'positive',
        message: 'Faktura byla označena jako uhrazená.',
      })
    }
  } finally {
    markPaidLoading.value = false
  }
}

const exportInvoice = () =>
  warehouseApiRoutesInvoicesExportInvoice({
    path: { invoice_code: invoice.value?.code ?? props.code },
    parseAs: 'blob',
  })

const fetchPdf = () =>
  warehouseApiRoutesInvoicesGetInvoicePdf({
    path: { invoice_code: invoice.value?.code ?? props.code },
  })

const printPdf = async () => {
  await printRecord('outbound_invoice', invoice.value?.code ?? props.code)
}

const openPdf = async () => {
  const response = await fetchPdf()
  if (!response.error) {
    const blobUrl = URL.createObjectURL(response.data as unknown as Blob)
    window.open(blobUrl, '_blank')
    setTimeout(() => URL.revokeObjectURL(blobUrl), 100)
  }
}
</script>
