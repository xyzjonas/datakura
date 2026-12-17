<template>
  <div class="flex min-w-60 flex-col gap-3 p-3" data-testid="orders-list-settings">
    <q-select
      :model-value="config.limit"
      :options="ORDERS_LIST_LIMITS"
      label="Počet objednávek"
      dense
      outlined
      @update:model-value="(limit: number) => (config = { ...config, limit })"
    />
    <div class="flex items-center gap-2">
      <q-select
        :model-value="config.sortBy"
        :options="ORDERS_LIST_SORT_OPTIONS"
        label="Řadit podle"
        emit-value
        map-options
        dense
        outlined
        class="flex-1"
        data-testid="sort-by"
        @update:model-value="(sortBy: OrdersListSortKey) => (config = { ...config, sortBy })"
      />
      <q-btn
        flat
        dense
        round
        :icon="config.sortDesc ? 'sym_o_arrow_downward' : 'sym_o_arrow_upward'"
        data-testid="sort-direction"
        @click="config = { ...config, sortDesc: !config.sortDesc }"
      >
        <q-tooltip>{{ config.sortDesc ? 'Sestupně' : 'Vzestupně' }}</q-tooltip>
      </q-btn>
    </div>
    <div class="flex flex-col">
      <span class="text-xs text-gray-5">Sloupce</span>
      <q-checkbox
        v-for="column in ORDERS_LIST_COLUMNS"
        :key="column.key"
        :model-value="config.columns.includes(column.key)"
        :label="column.label"
        :disable="config.columns.length === 1 && config.columns.includes(column.key)"
        dense
        :data-testid="`column-${column.key}`"
        @update:model-value="(checked: boolean) => toggle(column.key, checked)"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  ORDERS_LIST_COLUMNS,
  ORDERS_LIST_LIMITS,
  ORDERS_LIST_SORT_OPTIONS,
  type OrdersListColumnKey,
  type OrdersListConfig,
  type OrdersListSortKey,
} from './outbound-orders-list'

const config = defineModel<OrdersListConfig>({ required: true })

const toggle = (key: OrdersListColumnKey, checked: boolean) => {
  const columns = ORDERS_LIST_COLUMNS.map((c) => c.key).filter((k) =>
    k === key ? checked : config.value.columns.includes(k),
  )
  if (columns.length) {
    config.value = { ...config.value, columns }
  }
}
</script>
