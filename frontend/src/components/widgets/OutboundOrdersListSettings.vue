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
  type OrdersListColumnKey,
  type OrdersListConfig,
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
