<template>
  <MobileWarehouseOrderList
    v-if="scannerMode"
    v-model:page="page"
    v-model:search="search"
    v-model:hide-manufacturing="hideManufacturing"
    v-model:include-all="includeAll"
    v-model:show-completed="showCompleted"
    kind="outbound"
    title="Výdejky"
    search-placeholder="Vyhledat výdejku"
    empty-label="Žádné výdejky nenalezeny"
    :orders="orders"
    :loading="loading"
    :pages="pages"
  />
  <div v-else class="flex-1">
    <div class="mb-2 flex justify-between items-center">
      <div>
        <h1>Výdejky</h1>
        <h5 class="text-gray-5 mt-2">Soupis výdejek</h5>
      </div>
    </div>
    <q-table
      :rows="orders"
      :columns="sortableColumns"
      :loading="loading"
      loading-label="Načítám"
      flat
      v-model:pagination="pagination"
      @request="onPaginationChange"
      no-data-label="Žádné výdejky nenalezeny"
      :rows-per-page-options="[10, 30, 50, 100]"
      class="bg-transparent"
      :grid="$q.screen.lt.sm"
    >
      <template #item="props">
        <div class="q-pa-xs col-12">
          <OutboundWarehouseOrderGridCard :order="props.row" />
        </div>
      </template>

      <template #top-left>
        <SearchInput
          v-model="search"
          placeholder="Vyhledat výdejku"
          clearable
          :debounce="300"
          class="min-w-[260px] flex-1"
        ></SearchInput>
        <HideManufacturingToggle v-model="hideManufacturing" class="ml-4" />
        <ShowCompletedToggle v-model="showCompleted" class="ml-4" />
        <IncludeAllToggle v-model="includeAll" class="ml-4" />
      </template>
      <template #body-cell-code="props">
        <q-td>
          <a
            @click="
              $router.push({
                name: 'warehouseOutboundOrderDetail',
                params: { code: props.row.code },
              })
            "
            class="link"
            >{{ props.row.code }}</a
          >
        </q-td>
      </template>
      <template #body-cell-state="props">
        <q-td>
          <OutboundWarehouseOrderStateBadge :state="props.row.state" />
        </q-td>
      </template>
      <template #body-cell-order="props">
        <q-td>
          <a
            class="link"
            @click="
              $router.push({
                name:
                  props.row.order.type === 'Outbound'
                    ? 'outboundOrderDetail'
                    : 'manufacturingOrderDetail',
                params: { code: props.row.order.code },
              })
            "
            >{{ props.row.order.code }}</a
          >
          <OutboundOrderStateBadge
            v-if="props.row.order.type === 'Outbound'"
            :state="props.row.order.state"
            class="ml-2"
          />
          <ManufacturingOrderStateBadge v-else :state="props.row.order.state" class="ml-2" />
        </q-td>
      </template>
      <template #body-cell-completedCount="props">
        <q-td>
          <OrderProgress :order="props.row" height="16px" />
        </q-td>
      </template>
      <template #body-cell-customer="props">
        <q-td>
          <CustomerLink v-if="props.row.order?.customer" :customer="props.row.order.customer" />
        </q-td>
      </template>
    </q-table>
  </div>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesWarehouseGetOutboundWarehouseOrders,
  type OutboundWarehouseOrderSchema,
} from '@/client'
import ManufacturingOrderStateBadge from '@/components/manufacturing/ManufacturingOrderStateBadge.vue'
import OutboundOrderStateBadge from '@/components/order/OutboundOrderStateBadge.vue'
import OrderProgress from '@/components/OrderProgress.vue'
import OutboundWarehouseOrderGridCard from '@/components/putaway/OutboundWarehouseOrderGridCard.vue'
import OutboundWarehouseOrderStateBadge from '@/components/putaway/OutboundWarehouseOrderStateBadge.vue'
import SearchInput from '@/components/SearchInput.vue'
import IncludeAllToggle from '@/components/common/IncludeAllToggle.vue'
import ShowCompletedToggle from '@/components/common/ShowCompletedToggle.vue'
import HideManufacturingToggle from '@/components/warehouse/HideManufacturingToggle.vue'
import MobileWarehouseOrderList from '@/components/mobile/MobileWarehouseOrderList.vue'
import { useQueryProducts } from '@/composables/query/use-products-query'
import { useTableSort } from '@/composables/use-table-sort'
import { useAppSettings } from '@/composables/use-app-settings'
import { type QTableColumn, type QTableProps } from 'quasar'
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import CustomerLink from '@/components/links/CustomerLink.vue'

const { page, pageSize, search, hideManufacturing, includeAll, showCompleted } = useQueryProducts()
const { scannerMode } = useAppSettings()

const pagination = ref<NonNullable<QTableProps['pagination']>>({
  rowsPerPage: pageSize.value,
  page: page.value,
  rowsNumber: pageSize.value,
})

const { ordering, onRequest, withSortable } = useTableSort(
  {
    code: 'code',
    state: 'state',
    order: 'order',
    created: 'created',
    completedDate: 'completed_date',
  },
  pagination,
)

const orders = ref<OutboundWarehouseOrderSchema[]>([])
const loading = ref(false)
const fetchOrders = async () => {
  loading.value = true
  try {
    const res = await warehouseApiRoutesWarehouseGetOutboundWarehouseOrders({
      query: {
        page: page.value,
        page_size: pageSize.value,
        search_term: search.value,
        hide_manufacturing: hideManufacturing.value,
        show_completed: showCompleted.value || undefined,
        include_all: includeAll.value || undefined,
        ordering: ordering.value,
      },
    })
    if (res.data?.data) {
      orders.value = res.data.data
      pagination.value.rowsNumber = res.data.count
    }
  } finally {
    setTimeout(() => (loading.value = false), 300)
  }
}

onMounted(fetchOrders)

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

const { currentRoute } = useRouter()
watch(currentRoute, () => {
  if (!shouldNotFetch()) {
    fetchOrders()
  }
})

const pages = computed(() =>
  Math.max(1, Math.ceil(Number(pagination.value.rowsNumber ?? 0) / pageSize.value)),
)

watch([search, hideManufacturing, includeAll, showCompleted, scannerMode], () => {
  // a new search starts on the first page (the route watcher above then refetches)
  if (scannerMode.value && page.value !== 1) {
    page.value = 1
    return
  }
  fetchOrders()
})

watch(ordering, fetchOrders)

const dateTime = (val: string | null) =>
  val ? `${new Date(val).toLocaleDateString()} - ${new Date(val).toLocaleTimeString()}` : '—'

const columns: QTableColumn[] = [
  { name: 'code', field: 'code', label: 'Kód', align: 'left' },
  {
    name: 'order',
    field: (order: OutboundWarehouseOrderSchema) => order.order.code,
    label: 'Objednávka',
    align: 'left',
  },
  {
    name: 'customer',
    field: (order: OutboundWarehouseOrderSchema) => order.order.customer.name,
    label: 'Odběratel',
    align: 'left',
  },
  {
    name: 'created',
    field: 'created',
    label: 'Datum vytvoření',
    format: dateTime,
    align: 'left',
  },
  { name: 'state', field: 'state', label: 'Stav', align: 'left' },
  {
    name: 'completedCount',
    field: (order: OutboundWarehouseOrderSchema) => 1 - order.remaining_amount / order.total_amount,
    label: 'Expedováno',
    align: 'left',
  },
  {
    name: 'total_price_at_shipment',
    field: (order: OutboundWarehouseOrderSchema) =>
      Number(order.total_price_at_shipment) > 0
        ? `${Number(order.total_price_at_shipment).toFixed(2)} CZK`
        : '—',
    label: 'Cena výdeje',
    align: 'right',
  },
  {
    name: 'completedDate',
    field: 'completed_date',
    label: 'Datum ukončení výdeje',
    format: dateTime,
    align: 'left',
  },
]

const sortableColumns = withSortable(columns)
</script>
