<template>
  <q-table
    :rows="invoices"
    :columns="columns"
    :loading="loading"
    loading-label="Načítám"
    flat
    row-key="code"
    v-model:pagination="pagination"
    @request="onPaginationChange"
    no-data-label="Žádné faktury nenalezeny"
    :rows-per-page-options="[10, 30, 50, 100]"
    class="bg-transparent"
    :grid="$q.screen.lt.sm"
    selection="multiple"
    :selected="selectedRows"
    @update:selected="onSelected"
  >
    <template #top-left>
      <div class="flex flex-col gap-2">
        <InvoicesFilters v-model="filters" />
        <SelectAllFilteredButton
          v-if="canSelectAllFiltered || allFiltered"
          v-model="allFiltered"
          :count="pagination.rowsNumber ?? 0"
        />
      </div>
    </template>

    <template #item="props">
      <div class="q-pa-xs col-12">
        <InvoiceGridCard :invoice="props.row" :direction="direction" />
      </div>
    </template>

    <template #body-cell-code="props">
      <q-td>
        <a class="link" @click="goToInvoice(props.row.code)">{{ props.row.code }}</a>
        <InvoiceEmailStatusIcon :status="props.row.email_status" size="14px" class="ml-1" />
        <InvoiceManualEditIcon v-if="props.row.is_manually_edited" class="ml-1" />
      </q-td>
    </template>

    <template #body-cell-partner="props">
      <q-td>
        <CustomerLink :customer="props.row[direction === 'outbound' ? 'customer' : 'supplier']" />
      </q-td>
    </template>

    <template #body-cell-dueDate="props">
      <q-td>
        <span
          v-if="props.row.due_date && new Date(props.row.due_date) < new Date()"
          class="text-negative"
        >
          {{ props.row.due_date }} (po termínu)
        </span>
        <span v-else>
          {{ props.row.due_date }}
        </span>
      </q-td>
    </template>

    <template #body-cell-paid="props">
      <q-td>
        <InvoiceStatusBadge :status="props.row.status" />
      </q-td>
    </template>

    <template #body-cell-note="props">
      <q-td>
        <div class="max-w-xs truncate" :title="props.row.note ?? ''">
          {{ props.row.note ?? '' }}
        </div>
      </q-td>
    </template>
  </q-table>
</template>

<script setup lang="ts">
import type { InvoiceSchema } from '@/client'
import { useInvoicesQuery } from '@/composables/query/use-invoices-query'
import { useAppRouter } from '@/composables/use-app-router'
import { useTableSort } from '@/composables/use-table-sort'
import { type QTableColumn, type QTableProps, useQuasar } from 'quasar'
import { computed, onMounted, ref, watch, type Ref } from 'vue'
import { useRouter } from 'vue-router'
import InvoiceGridCard from './InvoiceGridCard.vue'
import InvoiceStatusBadge from '@/components/invoice/InvoiceStatusBadge.vue'
import InvoiceEmailStatusIcon from './InvoiceEmailStatusIcon.vue'
import InvoiceManualEditIcon from './InvoiceManualEditIcon.vue'
import CustomerLink from '../links/CustomerLink.vue'
import InvoicesFilters from './InvoicesFilters.vue'
import SelectAllFilteredButton from './SelectAllFilteredButton.vue'
import type { InvoiceSelection } from './invoice-selection'

export type Pagination = NonNullable<QTableProps['pagination']>

const props = defineProps<{
  fetchInvoices: (pagination: Ref<Pagination>, loading: Ref<boolean>) => Promise<InvoiceSchema[]>
  direction: 'inbound' | 'outbound'
}>()

const selection = defineModel<InvoiceSelection>('selection', {
  default: () => ({ codes: [], allFiltered: false, unconfirmed: 0, total: 0 }),
})

const { page, pageSize, filters } = useInvoicesQuery()
const { goToInvoice } = useAppRouter()
const { currentRoute } = useRouter()
const $q = useQuasar()

const pagination = ref<Pagination>({
  rowsPerPage: pageSize.value,
  page: page.value,
  rowsNumber: pageSize.value,
})

const { ordering, onRequest, withSortable } = useTableSort(
  {
    code: 'code',
    created: 'created',
    issuedDate: 'issued_date',
    dueDate: 'due_date',
    partner: props.direction === 'outbound' ? 'customer' : 'supplier',
    currency: 'currency',
  },
  pagination,
)

const invoices = ref<InvoiceSchema[]>([])
const loading = ref(false)

const selectedRows = ref<InvoiceSchema[]>([])
const allFiltered = ref(false)

const onSelected = (rows: readonly InvoiceSchema[]) => {
  allFiltered.value = false
  selectedRows.value = [...rows]
}

const clearSelection = () => {
  selectedRows.value = []
  allFiltered.value = false
}

const fetch = async () => {
  invoices.value = await props.fetchInvoices(pagination, loading)
  // "all filtered" keeps the whole visible page checked
  if (allFiltered.value) {
    selectedRows.value = [...invoices.value]
  }
}

/** The page is fully checked and more invoices match the filter. */
const canSelectAllFiltered = computed(
  () =>
    invoices.value.length > 0 &&
    (pagination.value.rowsNumber ?? 0) > invoices.value.length &&
    invoices.value.every((row) => selectedRows.value.some((sel) => sel.code === row.code)),
)

watch(
  [selectedRows, allFiltered, () => pagination.value.rowsNumber],
  () => {
    selection.value = {
      codes: selectedRows.value.map((row) => row.code),
      allFiltered: allFiltered.value,
      unconfirmed: selectedRows.value.filter((row) => row.status === 'awaiting_confirmation')
        .length,
      total: pagination.value.rowsNumber ?? 0,
    }
  },
  { immediate: true },
)

// a different filter is a different set of invoices
watch(
  () => JSON.stringify(filters.value),
  () => {
    clearSelection()
    pagination.value = { ...pagination.value, page: 1 }
    fetch()
  },
)

onMounted(fetch)

const shouldNotFetch = () => {
  return pagination.value.rowsPerPage === pageSize.value && pagination.value.page === page.value
}

const onPaginationChange = async (requestProp: { pagination: QTableProps['pagination'] }) => {
  if (!requestProp.pagination) {
    return
  }

  if (onRequest(requestProp.pagination)) {
    return
  }

  pagination.value = requestProp.pagination
  if (shouldNotFetch()) {
    return
  }

  page.value = Number(pagination.value.page)
  setTimeout(() => (pageSize.value = Number(pagination.value.rowsPerPage)), 1)
  setTimeout(() => fetch(), 2)
}

watch(ordering, fetch)

watch(currentRoute, () => {
  if (!shouldNotFetch()) {
    fetch()
  }
})

const resolvePartnerName = (invoice: InvoiceSchema) =>
  props.direction === 'outbound' ? (invoice.customer?.name ?? '-') : (invoice.supplier?.name ?? '-')

const columns = computed<QTableColumn[]>(() =>
  withSortable<QTableColumn>([
    {
      name: 'code',
      field: 'code',
      label: 'Kód',
      align: 'left',
    },
    {
      name: 'paid',
      field: 'status',
      label: 'Stav',
      align: 'left',
    },
    {
      name: 'created',
      field: 'created',
      label: 'Datum vytvoření',
      format: (val: string) =>
        `${new Date(val).toLocaleDateString()} - ${new Date(val).toLocaleTimeString()}`,
      align: 'left',
    },
    {
      name: 'issuedDate',
      field: 'issued_date',
      label: 'Vystaveno',
      align: 'left',
    },
    {
      name: 'dueDate',
      field: 'due_date',
      label: 'Splatnost',
      align: 'left',
    },
    {
      name: 'externalCode',
      field: 'external_code',
      label: 'Číslo objednávky zákazníka',
      align: 'left',
    },
    {
      name: 'partner',
      field: resolvePartnerName,
      label: props.direction === 'outbound' ? 'Odběratel' : 'Dodavatel',
      align: 'left',
    },
    {
      name: 'paymentMethod',
      field: (invoice: InvoiceSchema) => invoice.payment_method?.name,
      label: 'Platební metoda',
      align: 'left',
    },
    {
      name: 'currency',
      field: 'currency',
      label: 'Měna',
      align: 'left',
    },
    {
      name: 'note',
      field: 'note',
      label: 'Poznámka',
      align: 'left',
    },
  ]),
)
</script>
