<template>
  <q-table
    :rows="rows"
    :columns="columns"
    :loading="loading"
    loading-label="Načítám"
    flat
    row-key="id"
    v-model:pagination="pagination"
    @request="onPaginationChange"
    no-data-label="Žádné pohyby nenalezeny"
    :rows-per-page-options="[10, 20, 50, 100]"
    class="bg-transparent"
  >
    <template #top-left>
      <MovementsFilters v-model="filters" />
    </template>

    <template #body-cell-product="props">
      <q-td>
        <router-link
          class="link font-bold"
          :to="{ name: 'productDetail', params: { productCode: props.row.stock_product.code } }"
          >{{ props.row.stock_product.name }}</router-link
        >
        <div class="text-gray-5 text-xs">{{ props.row.stock_product.code }}</div>
      </q-td>
    </template>

    <template #body-cell-amount="props">
      <q-td class="whitespace-nowrap">
        {{ parseFloat(props.row.amount) }} {{ props.row.stock_product.unit_of_measure }}
      </q-td>
    </template>

    <template #body-cell-batch="props">
      <q-td>
        <router-link
          v-if="props.row.batch_id"
          class="link font-mono"
          :to="{ name: 'batchDetail', params: { id: props.row.batch_id } }"
          >{{ props.row.batch_barcode || `#${props.row.batch_id}` }}</router-link
        >
        <span v-else>-</span>
      </q-td>
    </template>

    <template #body-cell-item="props">
      <q-td>
        <router-link
          v-if="props.row.item"
          class="link"
          :to="{ name: 'warehouseItemDetail', params: { itemId: props.row.item.id } }"
          >#{{ props.row.item.id }}</router-link
        >
        <span v-else>-</span>
      </q-td>
    </template>

    <template #body-cell-order="props">
      <q-td>
        <router-link
          v-if="props.row.inbound_order_code"
          class="link"
          :to="{
            name: 'warehouseInboundOrderDetail',
            params: { code: props.row.inbound_order_code },
          }"
          >{{ props.row.inbound_order_code }}</router-link
        >
        <router-link
          v-else-if="props.row.outbound_order_code"
          class="link"
          :to="{
            name: 'warehouseOutboundOrderDetail',
            params: { code: props.row.outbound_order_code },
          }"
          >{{ props.row.outbound_order_code }}</router-link
        >
        <span v-else>-</span>
      </q-td>
    </template>
  </q-table>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesAnalyticsGetWarehouseMovements,
  type WarehouseMovementSchema,
} from '@/client'
import { useMovementsQuery } from '@/composables/query/use-movements-query'
import { useApi } from '@/composables/use-api'
import { formatDateTimeLong } from '@/utils/date'
import type { QTableColumn, QTableProps } from 'quasar'
import { onMounted, ref, watch } from 'vue'
import MovementsFilters from './MovementsFilters.vue'

type Pagination = NonNullable<QTableProps['pagination']>

const { onResponse } = useApi()
const { page, pageSize, filters, filterParams } = useMovementsQuery()

const rows = ref<WarehouseMovementSchema[]>([])
const loading = ref(false)
const pagination = ref<Pagination>({
  rowsPerPage: pageSize.value,
  page: page.value,
  rowsNumber: 0,
})

const fetchMovements = async () => {
  loading.value = true
  try {
    const response = await warehouseApiRoutesAnalyticsGetWarehouseMovements({
      query: { page: page.value, page_size: pageSize.value, ...filterParams.value },
    })
    const data = onResponse(response)
    if (data) {
      rows.value = data.data
      pagination.value = {
        ...pagination.value,
        page: page.value,
        rowsPerPage: pageSize.value,
        rowsNumber: data.count,
      }
    } else {
      rows.value = []
    }
  } finally {
    loading.value = false
  }
}

const onPaginationChange = (requestProp: { pagination: QTableProps['pagination'] }) => {
  const next = requestProp.pagination
  if (!next) {
    return
  }
  if (next.rowsPerPage !== pageSize.value) {
    // a different page size - start from the first page again
    pageSize.value = Number(next.rowsPerPage)
    page.value = 1
    return
  }
  page.value = Number(next.page)
}

// page, page size and filters live in the URL - any change refetches
watch([page, pageSize, () => JSON.stringify(filterParams.value)], fetchMovements)
onMounted(fetchMovements)

const columns: QTableColumn[] = [
  {
    name: 'movedAt',
    field: 'moved_at',
    label: 'Datum',
    align: 'left',
    format: (val: string) => formatDateTimeLong(val),
  },
  { name: 'product', field: 'stock_product', label: 'Produkt', align: 'left' },
  { name: 'amount', field: 'amount', label: 'Množství', align: 'right' },
  {
    name: 'from',
    field: 'location_from_code',
    label: 'Z místa',
    align: 'left',
    format: (val: string | null) => val ?? '-',
  },
  {
    name: 'to',
    field: 'location_to_code',
    label: 'Na místo',
    align: 'left',
    format: (val: string | null) => val ?? '-',
  },
  { name: 'batch', field: 'batch_id', label: 'Šarže', align: 'left' },
  { name: 'item', field: 'item', label: 'Položka', align: 'left' },
  { name: 'order', field: 'inbound_order_code', label: 'Doklad', align: 'left' },
  {
    name: 'worker',
    field: 'worker_username',
    label: 'Pracovník',
    align: 'left',
    format: (val: string | null) => val ?? '-',
  },
]
</script>
