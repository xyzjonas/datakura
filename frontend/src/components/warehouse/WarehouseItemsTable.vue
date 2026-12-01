<template>
  <q-table
    :rows="items"
    :columns="visibleColumns"
    row-key="id"
    flat
    class="bg-transparent"
    :pagination="{ rowsPerPage: 20 }"
    :no-data-label="noDataLabel"
  >
    <template #body-cell-product="props">
      <q-td>
        <router-link
          :to="{ name: 'productDetail', params: { productCode: props.row.product.code } }"
          class="link"
          >{{ props.row.product.name }}</router-link
        >
        <div class="text-xs text-gray-5">{{ props.row.product.code }}</div>
      </q-td>
    </template>
    <template #body-cell-batch="props">
      <q-td auto-width>
        <BatchBadge :batch-code="props.row.batch?.primary_barcode?.code" />
      </q-td>
    </template>
    <template #body-cell-packaging="props">
      <q-td auto-width><PackageTypeBadge :package-type="props.value" /></q-td>
    </template>
    <template #body-cell-location="props">
      <q-td>
        <router-link
          v-if="props.row.location"
          :to="{ name: 'warehouses', query: { location: props.row.location.code } }"
          class="link"
          >{{ props.row.location.code }}</router-link
        >
      </q-td>
    </template>
    <template #body-cell-amount="props">
      <q-td auto-width><WarehouseItemCountBadge :item="props.row" /></q-td>
    </template>
    <template #body-cell-detail="props">
      <q-td auto-width>
        <q-btn
          flat
          round
          size="sm"
          icon="sym_o_open_in_new"
          :to="{ name: 'warehouseItemDetail', params: { itemId: props.row.id } }"
        />
      </q-td>
    </template>
  </q-table>
</template>

<script setup lang="ts">
import type { WarehouseItemSchema } from '@/client'
import PackageTypeBadge from '@/components/PackageTypeBadge.vue'
import WarehouseItemCountBadge from '@/components/product/WarehouseItemCountBadge.vue'
import BatchBadge from '@/components/warehouse/BatchBadge.vue'
import type { QTableColumn } from 'quasar'
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    items: WarehouseItemSchema[]
    hideBatch?: boolean
    noDataLabel?: string
  }>(),
  { noDataLabel: 'Žádné zboží' },
)

const columns: QTableColumn<WarehouseItemSchema>[] = [
  {
    name: 'product',
    label: 'Produkt',
    field: (i) => i.product.name,
    align: 'left',
    sortable: true,
  },
  {
    name: 'batch',
    label: 'Šarže',
    field: (i) => i.batch?.primary_barcode?.code ?? '',
    align: 'left',
    sortable: true,
  },
  { name: 'packaging', label: 'Balení', field: (i) => i.package?.type, align: 'left' },
  {
    name: 'location',
    label: 'Lokace',
    field: (i) => i.location?.code ?? '',
    align: 'left',
    sortable: true,
  },
  { name: 'amount', label: 'Množství', field: (i) => i.amount, align: 'left', sortable: true },
  { name: 'detail', label: '', field: () => '', align: 'right' },
]

const visibleColumns = computed(() =>
  props.hideBatch ? columns.filter((c) => c.name !== 'batch') : columns,
)
</script>
