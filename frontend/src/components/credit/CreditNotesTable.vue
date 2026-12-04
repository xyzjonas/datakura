<template>
  <q-table
    :rows="notes"
    :columns="columns"
    :loading="loading"
    loading-label="Načítám"
    flat
    row-key="code"
    v-model:pagination="pagination"
    @request="onPaginationChange"
    no-data-label="Žádné dobropisy nenalezeny"
    :rows-per-page-options="[10, 30, 50, 100]"
    class="bg-transparent"
  >
    <template #top>
      <CreditNoteFilters :direction="direction" class="w-full" />
    </template>

    <template #body-cell-code="props">
      <q-td>
        <a class="link" @click="goToCreditNote(direction, props.row.code)">{{ props.row.code }}</a>
      </q-td>
    </template>

    <template #body-cell-state="props">
      <q-td><GenericStateBadge :state="props.row.state" /></q-td>
    </template>

    <template #body-cell-order="props">
      <q-td>
        <a
          class="link"
          @click="
            direction === 'issued'
              ? goToOrderOut(props.row.order.code)
              : goToOrderIn(props.row.order.code)
          "
          >{{ props.row.order.code }}</a
        >
      </q-td>
    </template>

    <template #body-cell-party="props">
      <q-td>
        <CustomerLink :customer="partyOf(props.row)" />
      </q-td>
    </template>

    <template #body-cell-reason="props">
      <q-td>
        <div class="max-w-xs truncate" :title="props.row.reason ?? ''">
          {{ props.row.reason ?? '' }}
        </div>
      </q-td>
    </template>
  </q-table>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesCreditNotesGetCreditNotes,
  type CreditNoteDirection,
  type CreditNoteSchema,
} from '@/client'
import GenericStateBadge from '@/components/GenericStateBadge.vue'
import CustomerLink from '@/components/links/CustomerLink.vue'
import { useCreditNotesQuery } from '@/composables/query/use-credit-notes-query'
import { useQueryProducts } from '@/composables/query/use-products-query'
import { useApi } from '@/composables/use-api'
import { useAppRouter } from '@/composables/use-app-router'
import { useTableSort } from '@/composables/use-table-sort'
import { type QTableColumn, type QTableProps } from 'quasar'
import { computed, ref, watch } from 'vue'
import CreditNoteFilters from './CreditNoteFilters.vue'
import { CREDIT_NOTE_DIRECTION_LABELS } from './credit-note-states'

type Pagination = NonNullable<QTableProps['pagination']>

const props = defineProps<{ direction: CreditNoteDirection }>()

const { goToCreditNote, goToOrderIn, goToOrderOut } = useAppRouter()
const { onResponse } = useApi()
const { page, pageSize, search, state, year, yearOf, confirmedFrom, confirmedTo } =
  useCreditNotesQuery()
const { customerCode } = useQueryProducts()

const pagination = ref<Pagination>({
  rowsPerPage: pageSize.value,
  page: page.value,
  rowsNumber: 0,
})

const { ordering, onRequest, withSortable } = useTableSort(
  {
    code: 'code',
    state: 'state',
    confirmedDate: 'confirmed_date',
    created: 'created',
    order: 'order',
    party: props.direction === 'issued' ? 'customer' : 'supplier',
    reason: 'reason',
  },
  pagination,
)

const notes = ref<CreditNoteSchema[]>([])
const loading = ref(false)

const fetch = async () => {
  loading.value = true
  try {
    const response = await warehouseApiRoutesCreditNotesGetCreditNotes({
      path: { direction: props.direction },
      query: {
        page: page.value,
        page_size: pageSize.value,
        search_term: search.value || undefined,
        ordering: ordering.value,
        counterparty_code: customerCode.value || undefined,
        state: state.value ?? undefined,
        year: year.value ?? undefined,
        year_of: yearOf.value,
        confirmed_from: confirmedFrom.value ?? undefined,
        confirmed_to: confirmedTo.value ?? undefined,
      },
    })
    const data = onResponse(response)
    if (data) {
      notes.value = data.data
      pagination.value = {
        ...pagination.value,
        page: page.value,
        rowsPerPage: pageSize.value,
        rowsNumber: data.count,
      }
    }
  } finally {
    loading.value = false
  }
}

watch(
  [page, pageSize, search, state, year, yearOf, confirmedFrom, confirmedTo, customerCode, ordering],
  fetch,
  { immediate: true },
)

const onPaginationChange = (request: { pagination: QTableProps['pagination'] }) => {
  const requested = request.pagination
  if (!requested || onRequest(requested)) {
    return
  }
  if (requested.rowsPerPage !== pageSize.value) {
    pageSize.value = Number(requested.rowsPerPage)
  }
  if (requested.page !== page.value) {
    page.value = Number(requested.page)
  }
}

const partyOf = (note: CreditNoteSchema) =>
  props.direction === 'issued' ? note.order.customer : note.order.supplier

const columns = computed<QTableColumn[]>(() =>
  withSortable<QTableColumn>([
    { name: 'code', field: 'code', label: 'Kód', align: 'left' },
    { name: 'state', field: 'state', label: 'Stav', align: 'left' },
    { name: 'confirmedDate', field: 'confirmed_date', label: 'Potvrzeno', align: 'left' },
    {
      name: 'created',
      field: 'created',
      label: 'Datum vytvoření',
      format: (val: string) => new Date(val).toLocaleDateString(),
      align: 'left',
    },
    {
      name: 'order',
      field: (note: CreditNoteSchema) => note.order.code,
      label: 'Objednávka',
      align: 'left',
    },
    {
      name: 'party',
      field: (note: CreditNoteSchema) => partyOf(note).name,
      label: CREDIT_NOTE_DIRECTION_LABELS[props.direction].party,
      align: 'left',
    },
    { name: 'reason', field: 'reason', label: 'Důvod', align: 'left' },
    {
      name: 'total',
      field: (note: CreditNoteSchema) => `${note.total_price.toFixed(2)} ${note.order.currency}`,
      label: 'Celkem bez DPH',
      align: 'right',
    },
    {
      name: 'totalWithTax',
      field: (note: CreditNoteSchema) =>
        `${note.total_price_with_tax.toFixed(2)} ${note.order.currency}`,
      label: 'Celkem s DPH',
      align: 'right',
    },
  ]),
)
</script>
