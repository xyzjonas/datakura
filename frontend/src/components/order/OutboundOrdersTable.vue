<template>
  <q-table
    :rows="orders"
    :columns="columns"
    :loading="loading"
    loading-label="Nacitam"
    flat
    row-key="code"
    v-model:pagination="pagination"
    @request="onPaginationChange"
    no-data-label="Zadne objednavky nenalezeny"
    :rows-per-page-options="[10, 30, 50, 100]"
    class="bg-transparent"
    :grid="$q.screen.lt.sm"
  >
    <template #top-left>
      <div class="flex gap-2 items-start flex-wrap">
        <SearchInput
          v-model="search"
          :placeholder="calculations ? 'Vyhledat nabídku' : 'Vyhledat objednavku'"
          clearable
          :debounce="300"
          class="min-w-[260px] flex-1"
        />
        <CustomerSearchSelect
          v-model="customerFilter"
          label="Odberatel"
          dense
          placeholder="Vyhledat subjekt podle názvu, kódu, IČO nebo DIČ."
          :hint="undefined"
          :autofocus="false"
          :required="false"
          class="min-w-[260px] flex-1"
        />
        <StockProductSearchSelect
          v-model="stockProductCode"
          :label="calculations ? 'Produkt v nabídce' : 'Produkt v objednavce'"
          hint=""
          class="min-w-[300px] flex-1"
        />
        <template v-if="!calculations">
          <q-select
            v-model="invoiceState"
            :options="invoiceStateOptions"
            label="Faktura"
            dense
            outlined
            emit-value
            map-options
            class="min-w-[180px]"
          />
          <DateRangeFilter v-model="shippedRange" placeholder="Datum expedice" />
        </template>
        <IncludeAllToggle v-model="includeAll" />
      </div>
    </template>

    <template #item="props">
      <div class="q-pa-xs col-12">
        <div class="flex items-start gap-3">
          <div
            v-if="invoiceMode"
            class="mt-4 flex h-10 w-10 shrink-0 items-center justify-center rounded-full border border-[#d8e2ec] bg-white"
          >
            <q-checkbox
              :model-value="isSelected(props.row.code)"
              :disable="!canSelect(props.row)"
              @update:model-value="(checked) => toggleOrderSelection(props.row, checked)"
            />
            <q-tooltip v-if="getSelectionReason(props.row)">
              {{ getSelectionReasonLabel(props.row) }}
            </q-tooltip>
          </div>
          <component
            :is="OutboundOrderGridCard"
            :order="props.row"
            :detail-route-name="outboundDocumentApi.detailRouteName()"
            class="flex-1"
          />
        </div>
      </div>
    </template>

    <template #header-cell-select>
      <q-th auto-width>
        <q-checkbox
          v-if="invoiceMode"
          :model-value="allVisibleSelected"
          :indeterminate="someVisibleSelected && !allVisibleSelected"
          :disable="visibleSelectableOrders.length === 0"
          @update:model-value="toggleVisibleSelection"
        >
          <q-tooltip v-if="selectAllHint">{{ selectAllHint }}</q-tooltip>
        </q-checkbox>
      </q-th>
    </template>

    <template #body-cell-select="props">
      <q-td auto-width>
        <div class="flex justify-center">
          <q-checkbox
            v-if="invoiceMode"
            :model-value="isSelected(props.row.code)"
            :disable="!canSelect(props.row)"
            @update:model-value="(checked) => toggleOrderSelection(props.row, checked)"
          />
          <q-tooltip v-if="getSelectionReason(props.row)">
            {{ getSelectionReasonLabel(props.row) }}
          </q-tooltip>
        </div>
      </q-td>
    </template>

    <template #body-cell-code="props">
      <q-td>
        <router-link
          :to="{ name: outboundDocumentApi.detailRouteName(), params: { code: props.row.code } }"
          class="link"
        >
          {{ props.row.code }}
        </router-link>
      </q-td>
    </template>

    <template #body-cell-expeditionDate="props">
      <q-td :props="props">
        <ExpeditionDate
          :date="props.row.expedition_date"
          :actual="props.row.expedition_date_actual"
        />
      </q-td>
    </template>

    <template #body-cell-externalCode="props">
      <q-td>
        <div class="flex items-center gap-1">
          <span :class="props.row.duplicate_external_codes?.length ? 'text-negative' : ''">{{
            props.row.external_code
          }}</span>
          <DuplicateCodeBadge :codes="props.row.duplicate_external_codes" />
        </div>
      </q-td>
    </template>

    <template #body-cell-state="props">
      <q-td>
        <OutboundOrderStateBadge :state="props.row.state" />
        <QuickSellBadge v-if="props.row.is_quick" class="ml-1" />
      </q-td>
    </template>

    <template #body-cell-customer="props">
      <q-td>
        <div class="flex items-center gap-1 flex-nowrap">
          <q-btn
            flat
            round
            dense
            color="primary"
            size="sm"
            icon="sym_o_filter_alt"
            aria-label="Filtrovat odberatele"
            @click.stop="customerFilter = props.row.customer"
          >
            <q-tooltip>Filtrovat tohoto odberatele</q-tooltip>
          </q-btn>
          <CustomerLink v-if="props.row.customer" :customer="props.row.customer" />
        </div>
      </q-td>
    </template>

    <template #body-cell-warehouseOrder="props">
      <q-td>
        <router-link
          v-if="primaryWarehouseOrder(props.row)"
          :to="{
            name: 'warehouseOutboundOrderDetail',
            params: { code: primaryWarehouseOrder(props.row)?.code },
          }"
          class="link"
        >
          {{ primaryWarehouseOrder(props.row)?.code }}
          <OutboundWarehouseOrderStateBadge
            :state="primaryWarehouseOrder(props.row)?.state ?? 'pending'"
            class="ml-1"
          />
        </router-link>
      </q-td>
    </template>
  </q-table>
</template>

<script setup lang="ts">
import DuplicateCodeBadge from './DuplicateCodeBadge.vue'
import {
  type OutboundOrderSchema,
  type PagedOutboundCalculationSchema,
  type PagedOutboundOrderSchema,
} from '@/client'
import OutboundOrderGridCard from '@/components/order/OutboundOrderGridCard.vue'
import OutboundOrderStateBadge from '@/components/order/OutboundOrderStateBadge.vue'
import QuickSellBadge from '@/components/QuickSellBadge.vue'
import OutboundWarehouseOrderStateBadge from '@/components/putaway/OutboundWarehouseOrderStateBadge.vue'
import DateRangeFilter from '@/components/common/DateRangeFilter.vue'
import IncludeAllToggle from '@/components/common/IncludeAllToggle.vue'
import SearchInput from '@/components/SearchInput.vue'
import CustomerSearchSelect from '@/components/selects/CustomerSearchSelect.vue'
import StockProductSearchSelect from '@/components/selects/StockProductSearchSelect.vue'
import { useQueryProducts } from '@/composables/query/use-products-query'
import { useCustomerFilter } from '@/composables/use-customer-filter'
import { useApi } from '@/composables/use-api'
import { useTableSort } from '@/composables/use-table-sort'
import { useOutboundDocumentApi } from '@/composables/use-outbound-document-api'
import { currentMonthRange, formatDateWithYear } from '@/utils/date'
import { calculateTotalPrice } from '@/utils/total-price'
import { useQuasar, type QTableColumn, type QTableProps } from 'quasar'
import { computed, onMounted, ref, watch } from 'vue'
import CustomerLink from '../links/CustomerLink.vue'
import ExpeditionDate from './ExpeditionDate.vue'
import {
  canGroupOutboundOrderForInvoice,
  getSelectableOutboundOrders,
  getOutboundInvoiceSelectionBlockReason,
  outboundInvoiceSelectionReasonLabel,
} from './outbound-invoice'

export type Pagination = NonNullable<QTableProps['pagination']>

const props = withDefaults(
  defineProps<{
    invoiceMode?: boolean
    /** list calculations (not yet confirmed with the client) instead of orders */
    calculations?: boolean
  }>(),
  {
    invoiceMode: false,
    calculations: false,
  },
)

const selectedOrders = defineModel<OutboundOrderSchema[]>('selectedOrders', { default: [] })
const {
  page,
  pageSize,
  search,
  stockProductCode,
  includeAll,
  invoiceState,
  shippedRange,
  shippedRangeTouched,
} = useQueryProducts()
const { customerCode, customerFilter } = useCustomerFilter()

const invoiceStateOptions = [
  { label: 'Všechny', value: null },
  { label: 'Bez faktury', value: 'without_invoice' },
  { label: 'S fakturou', value: 'with_invoice' },
]
const { onResponse } = useApi()
const outboundDocumentApi = useOutboundDocumentApi(() =>
  props.calculations ? 'calculation' : 'order',
)
const $q = useQuasar()

const pagination = ref<Pagination>({
  rowsPerPage: pageSize.value,
  page: page.value,
  rowsNumber: pageSize.value,
})

const { ordering, onRequest, withSortable } = useTableSort(
  {
    code: 'code',
    state: 'state',
    created: 'created',
    customer: 'customer',
    expeditionDate: 'expedition_date',
    // calculations have no calculation code column
    ...(props.calculations ? {} : { calculationCode: 'calculation' }),
  },
  pagination,
)

const orders = ref<OutboundOrderSchema[]>([])
const loading = ref(false)

const fetchOrders = async () => {
  loading.value = true
  try {
    const response = await outboundDocumentApi.list({
      page: page.value,
      page_size: pageSize.value,
      search_term: search.value,
      customer_code: customerCode.value ?? undefined,
      stock_product_code: stockProductCode.value,
      include_all: includeAll.value,
      ...(props.calculations
        ? {}
        : {
            invoice_state: invoiceState.value,
            shipped_from: shippedRange.value.from,
            shipped_to: shippedRange.value.to,
          }),
      ordering: ordering.value,
    })
    const data = onResponse<PagedOutboundOrderSchema | PagedOutboundCalculationSchema>(response)
    if (data) {
      pagination.value.rowsNumber = data.count
      orders.value = data.data as OutboundOrderSchema[]
      syncSelection()
      return
    }

    orders.value = []
    syncSelection()
  } finally {
    setTimeout(() => (loading.value = false), 300)
  }
}

// invoicing starts from the orders shipped this month (the range can be cleared)
const applyDefaultShippedRange = () => {
  if (props.invoiceMode && !props.calculations && !shippedRangeTouched.value) {
    shippedRange.value = currentMonthRange()
    return true
  }
  return false
}

onMounted(() => {
  if (!applyDefaultShippedRange()) {
    fetchOrders()
  }
})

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
  setTimeout(() => fetchOrders(), 2)
}

watch(search, fetchOrders)
watch(customerCode, fetchOrders)
watch(stockProductCode, fetchOrders)
watch(includeAll, fetchOrders)
watch(invoiceState, fetchOrders)
watch(() => `${shippedRange.value.from}|${shippedRange.value.to}`, fetchOrders)
watch(ordering, fetchOrders)

watch(
  () => props.invoiceMode,
  (isEnabled) => {
    if (isEnabled) {
      applyDefaultShippedRange()
    } else {
      selectedOrders.value = []
      return
    }
    includeAll.value = true
  },
)

const selectionAnchor = computed(() => selectedOrders.value[0])

const syncSelection = () => {
  const rowsByCode = new Map(orders.value.map((order) => [order.code, order]))
  selectedOrders.value = selectedOrders.value
    .map((order) => rowsByCode.get(order.code))
    .filter((order): order is OutboundOrderSchema => !!order)

  if (!selectedOrders.value.length) {
    return
  }

  const anchor = selectedOrders.value[0]
  selectedOrders.value = selectedOrders.value.filter((order) =>
    canGroupOutboundOrderForInvoice(order, anchor),
  )
}

const getSelectionReason = (order: OutboundOrderSchema) =>
  getOutboundInvoiceSelectionBlockReason(order, selectionAnchor.value)

const getSelectionReasonLabel = (order: OutboundOrderSchema) => {
  const reason = getSelectionReason(order)
  return reason ? outboundInvoiceSelectionReasonLabel[reason] : ''
}

const canSelect = (order: OutboundOrderSchema) => !getSelectionReason(order)

const isSelected = (code: string) => selectedOrders.value.some((order) => order.code === code)

const toggleOrderSelection = (order: OutboundOrderSchema, checked: boolean) => {
  if (!canSelect(order) && checked) {
    return
  }

  if (checked) {
    if (!isSelected(order.code)) {
      selectedOrders.value = [...selectedOrders.value, order]
    }
    return
  }

  selectedOrders.value = selectedOrders.value.filter(
    (selectedOrder) => selectedOrder.code !== order.code,
  )
}

const visibleSelection = computed(() =>
  getSelectableOutboundOrders(orders.value, selectionAnchor.value),
)
const visibleSelectionAnchor = computed(() => visibleSelection.value.anchor)
const visibleSelectableOrders = computed(() => visibleSelection.value.selectable)

const hasMixedVisibleGroups = computed(() =>
  orders.value.some(
    (order) =>
      canGroupOutboundOrderForInvoice(order) && !visibleSelectableOrders.value.includes(order),
  ),
)

const selectAllHint = computed(() => {
  if (!visibleSelectableOrders.value.length) {
    return 'No invoiceable orders on this page'
  }
  return hasMixedVisibleGroups.value
    ? 'Only orders of the first customer and currency are selected'
    : ''
})

const allVisibleSelected = computed(
  () =>
    visibleSelectableOrders.value.length > 0 &&
    visibleSelectableOrders.value.every((order) => isSelected(order.code)),
)

const someVisibleSelected = computed(() =>
  visibleSelectableOrders.value.some((order) => isSelected(order.code)),
)

const toggleVisibleSelection = (checked: boolean) => {
  if (!visibleSelectionAnchor.value) {
    return
  }

  if (!checked) {
    const visibleCodes = new Set(visibleSelectableOrders.value.map((order) => order.code))
    selectedOrders.value = selectedOrders.value.filter((order) => !visibleCodes.has(order.code))
    return
  }

  const selectedCodes = new Set(selectedOrders.value.map((order) => order.code))
  selectedOrders.value = [
    ...selectedOrders.value,
    ...visibleSelectableOrders.value.filter((order) => !selectedCodes.has(order.code)),
  ]
}

const primaryWarehouseOrder = (order: OutboundOrderSchema) => {
  const warehouseOrders = order.warehouse_orders ?? []
  // a cancelled V is never the "open" one
  const activeOrders = warehouseOrders.filter(
    (warehouseOrder) => warehouseOrder.state !== 'cancelled',
  )
  return (
    activeOrders.find((warehouseOrder) => warehouseOrder.state !== 'completed') ??
    activeOrders[0] ??
    warehouseOrders[0]
  )
}

const columns = computed<QTableColumn[]>(() => {
  const baseColumns: QTableColumn[] = [
    { name: 'code', field: 'code', label: 'Kod', align: 'left' },
    {
      name: 'customer',
      field: (order: OutboundOrderSchema) => order.customer.name,
      label: 'Odberatel',
      align: 'left',
    },
    { name: 'externalCode', field: 'external_code', label: 'Externi kod', align: 'left' },
    ...(props.calculations
      ? []
      : [
          {
            name: 'expeditionDate',
            field: 'expedition_date',
            label: 'Datum expedice',
            align: 'left',
          } satisfies QTableColumn,
        ]),
    {
      name: 'deliveryDate',
      field: 'requested_delivery_date',
      label: 'Datum dodani',
      format: (val: string | null) => formatDateWithYear(val),
      align: 'left',
    },
    { name: 'state', field: 'state', label: 'Stav', align: 'left' },
    {
      name: 'itemsCount',
      field: (order: OutboundOrderSchema) => order.items?.length ?? 0,
      label: 'Pocet polozek',
      align: 'left',
    },
    {
      name: 'price',
      field: (order: OutboundOrderSchema) =>
        `${calculateTotalPrice(order.items)} ${order.currency}`,
      label: 'Celkova castka',
      align: 'left',
    },
    ...(props.calculations
      ? []
      : [
          {
            name: 'warehouseOrder',
            field: (order: OutboundOrderSchema) => order.warehouse_order_codes?.join(', '),
            label: 'Dodaci list / Vydejka',
            align: 'left',
          } satisfies QTableColumn,
          {
            name: 'calculationCode',
            field: (order: OutboundOrderSchema) => order.calculation_code ?? '',
            label: 'Kalkulace',
            align: 'left',
          } satisfies QTableColumn,
        ]),
    {
      name: 'description',
      field: (order: OutboundOrderSchema) => order.description ?? '',
      label: 'Popis',
      align: 'left',
      style: 'max-width: 20rem; white-space: normal',
    },
    {
      name: 'created',
      field: 'created',
      label: 'Datum vytvoreni',
      format: (val: string) =>
        `${new Date(val).toLocaleDateString()} - ${new Date(val).toLocaleTimeString()}`,
      align: 'left',
    },
  ]

  if (!props.invoiceMode) {
    return withSortable(baseColumns)
  }

  return [
    {
      name: 'select',
      field: 'select',
      label: '',
      align: 'left',
    },
    ...withSortable(baseColumns),
  ]
})

defineExpose({
  refresh: fetchOrders,
})
</script>
