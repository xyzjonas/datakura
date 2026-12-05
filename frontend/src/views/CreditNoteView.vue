<template>
  <div v-if="note" class="flex w-full flex-col gap-3">
    <div class="flex justify-between">
      <q-breadcrumbs>
        <q-breadcrumbs-el label="Home" :to="{ name: 'home' }" />
        <q-breadcrumbs-el
          label="Dobropisy"
          :to="{ name: 'creditNotes', query: { tab: direction } }"
        />
        <q-breadcrumbs-el :label="note.code" />
      </q-breadcrumbs>
      <q-btn
        flat
        dense
        color="primary"
        icon="sym_o_query_stats"
        data-test="credit-note-history-button"
        @click="auditDialog = true"
      >
        <q-tooltip :offset="[0, 10]">Zobrazit historii</q-tooltip>
      </q-btn>
    </div>

    <div class="flex items-center justify-between" data-test="credit-note-title-row">
      <div class="flex items-center gap-3">
        <div>
          <span class="text-muted">{{ CREDIT_NOTE_DIRECTION_LABELS[direction].document }}</span>
          <h1 class="mb-1 h1">{{ note.code }}</h1>
        </div>
        <GenericStateBadge :state="note.state" />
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
        <template #more>
          <DocumentActionsMenu v-if="isConfirmed || isWaiting">
            <AccountingExportMenuItem
              v-if="isConfirmed"
              :fetch-export="exportNote"
              :filename="`${note.code}.xml`"
            />
            <template v-if="isWaiting" #danger>
              <DocumentMenuItem
                danger
                icon="sym_o_block"
                label="Zamítnout"
                data-test="reject-button"
                @click="openTransition('rejected')"
              />
            </template>
          </DocumentActionsMenu>
        </template>
      </DocumentHeaderActions>
    </div>

    <div class="grid gap-3 lg:grid-cols-[1fr_1fr_0.9fr]">
      <CustomerCard
        v-if="counterparty"
        :customer="counterparty"
        :title="CREDIT_NOTE_DIRECTION_LABELS[direction].party.toUpperCase()"
      />
      <LinkedEntitiesCard
        :show-inbound-order="direction === 'received'"
        :inbound-order="note.order"
        :show-outbound-order="direction === 'issued'"
        :outbound-order="note.order"
      />
      <CreditNoteHeaderCard
        v-model:editing="headerEditing"
        :note="note"
        :saving="headerSaving"
        @save="saveHeader"
      />
    </div>

    <h2 class="mt-4">Položky dobropisu</h2>
    <CreditNoteItemsTable
      v-model:editing="itemsEditing"
      :items="note.items"
      :currency="note.order.currency"
      :saving="itemsSaving"
      @save="saveItems"
    />

    <WorkflowActionBar v-if="isWaiting" label="Čeká na potvrzení" class="mt-auto">
      <q-btn
        unelevated
        color="positive"
        icon="sym_o_check"
        label="Potvrdit"
        data-test="confirm-button"
        @click="openTransition('confirmed')"
      />
    </WorkflowActionBar>
  </div>

  <ForegroundPanel v-else class="grid w-full content-center justify-center text-center">
    <span class="text-5xl text-gray-5">404</span>
    <span class="text-lg text-gray-5">DOBROPIS NENALEZEN</span>
  </ForegroundPanel>

  <CreditNoteTransitionDialog
    v-model:show="transitionDialog"
    :action="transitionAction"
    :loading="transitionLoading"
    @submit="transition"
  />

  <AuditLogDialog
    v-if="note"
    v-model:show="auditDialog"
    :source="direction === 'issued' ? 'credit-note-issued' : 'credit-note-received'"
    :code="note.code"
    title="Historie změn dobropisu"
  />
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesCreditNotesGetCreditNote,
  warehouseApiRoutesCreditNotesExportCreditNote,
  warehouseApiRoutesCreditNotesGetCreditNotePdf,
  warehouseApiRoutesCreditNotesTransitionCreditNote,
  warehouseApiRoutesCreditNotesUpdateCreditNote,
  warehouseApiRoutesCreditNotesUpdateCreditNoteItems,
  type CreditNoteDirection,
  type CreditNoteSchema,
  type CreditNoteUpdateSchema,
} from '@/client'
import AccountingExportMenuItem from '@/components/document/AccountingExportMenuItem.vue'
import DocumentActionsMenu from '@/components/document/DocumentActionsMenu.vue'
import DocumentHeaderActions from '@/components/document/DocumentHeaderActions.vue'
import DocumentMenuItem from '@/components/document/DocumentMenuItem.vue'
import WorkflowActionBar from '@/components/document/WorkflowActionBar.vue'
import CreditNoteHeaderCard from '@/components/credit/CreditNoteHeaderCard.vue'
import CreditNoteItemsTable from '@/components/credit/CreditNoteItemsTable.vue'
import { CREDIT_NOTE_DIRECTION_LABELS } from '@/components/credit/credit-note-states'
import CreditNoteTransitionDialog from '@/components/credit/CreditNoteTransitionDialog.vue'
import CustomerCard from '@/components/customer/CustomerCard.vue'
import ForegroundPanel from '@/components/ForegroundPanel.vue'
import GenericStateBadge from '@/components/GenericStateBadge.vue'
import LinkedEntitiesCard from '@/components/order/LinkedEntitiesCard.vue'
import PrintDropdownButton from '@/components/PrintDropdownButton.vue'
import AuditLogDialog from '@/components/warehouse/AuditLogDialog.vue'
import { useApi } from '@/composables/use-api'
import { usePrint } from '@/composables/use-print'
import { useQuasar } from 'quasar'
import { computed, ref, watch } from 'vue'

const props = defineProps<{ code: string; direction: CreditNoteDirection }>()

const note = ref<CreditNoteSchema>()
const auditDialog = ref(false)
const headerEditing = ref(false)
const headerSaving = ref(false)
const itemsEditing = ref(false)
const itemsSaving = ref(false)
const transitionDialog = ref(false)
const transitionAction = ref<'confirmed' | 'rejected'>('confirmed')
const transitionLoading = ref(false)

const { onResponse } = useApi()
const { printRecord } = usePrint()
const $q = useQuasar()

const isConfirmed = computed(() => note.value?.state === 'confirmed')
const isWaiting = computed(() => note.value?.state === 'waiting_for_confirmation')

const path = computed(() => ({ direction: props.direction, code: props.code }))
const counterparty = computed(() =>
  props.direction === 'issued' ? note.value?.order.customer : note.value?.order.supplier,
)

watch(
  path,
  async (current) => {
    const response = await warehouseApiRoutesCreditNotesGetCreditNote({ path: current })
    note.value = onResponse(response)?.data
  },
  { immediate: true },
)

/** Shows the note as the server saved it */
const applySaved = (saved: CreditNoteSchema | undefined, message: string) => {
  if (!saved) {
    return false
  }
  note.value = saved
  $q.notify({ type: 'positive', message })
  return true
}

const saveHeader = async (body: CreditNoteUpdateSchema) => {
  headerSaving.value = true
  try {
    const response = await warehouseApiRoutesCreditNotesUpdateCreditNote({
      path: path.value,
      body,
    })
    if (applySaved(onResponse(response)?.data, 'Dobropis byl upraven.')) {
      headerEditing.value = false
    }
  } finally {
    headerSaving.value = false
  }
}

const saveItems = async (
  rows: { id: number; amount: number; unit_price: number; tax_rate: number }[],
) => {
  itemsSaving.value = true
  try {
    const response = await warehouseApiRoutesCreditNotesUpdateCreditNoteItems({
      path: path.value,
      body: { items: rows },
    })
    if (applySaved(onResponse(response)?.data, 'Položky dobropisu byly upraveny.')) {
      itemsEditing.value = false
    }
  } finally {
    itemsSaving.value = false
  }
}

const openTransition = (action: 'confirmed' | 'rejected') => {
  transitionAction.value = action
  transitionDialog.value = true
}

const transition = async (confirmedDate: string | undefined) => {
  const confirming = transitionAction.value === 'confirmed'
  transitionLoading.value = true
  try {
    const response = await warehouseApiRoutesCreditNotesTransitionCreditNote({
      path: path.value,
      body: {
        state: transitionAction.value,
        confirmed_date: confirming ? confirmedDate : undefined,
      },
    })
    const message = confirming ? 'Dobropis byl potvrzen.' : 'Dobropis byl zamítnut.'
    if (applySaved(onResponse(response)?.data, message)) {
      transitionDialog.value = false
    }
  } finally {
    transitionLoading.value = false
  }
}

const exportNote = () =>
  warehouseApiRoutesCreditNotesExportCreditNote({ path: path.value, parseAs: 'blob' })

const openPdf = async () => {
  const response = await warehouseApiRoutesCreditNotesGetCreditNotePdf({ path: path.value })
  if (!response.error) {
    const blobUrl = URL.createObjectURL(response.data as unknown as Blob)
    window.open(blobUrl, '_blank')
    setTimeout(() => URL.revokeObjectURL(blobUrl), 100)
  }
}

const printPdf = async () => {
  await printRecord(
    props.direction === 'issued' ? 'credit_note_issued' : 'credit_note_received',
    props.code,
  )
}
</script>
