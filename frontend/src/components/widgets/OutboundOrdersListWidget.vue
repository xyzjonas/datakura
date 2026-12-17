<template>
  <ForegroundPanel no-padding class="relative flex flex-col overflow-hidden">
    <template #header>
      <div class="flex items-center">
        <router-link
          :to="{ name: 'orders' }"
          class="link text-xs font-semibold uppercase tracking-wide"
          data-testid="all-orders-link"
        >
          Odchozí objednávky
        </router-link>
        <q-btn
          flat
          dense
          rounded
          size="sm"
          icon="sym_o_settings"
          class="ml-auto"
          data-testid="configure"
        >
          <q-tooltip>Nastavit</q-tooltip>
          <q-menu>
            <OutboundOrdersListSettings v-model="config" />
          </q-menu>
        </q-btn>
      </div>
    </template>

    <q-inner-loading :showing="loading">
      <q-spinner color="primary" size="32px" />
    </q-inner-loading>

    <div
      v-if="errorMessage"
      class="px-5 py-8 text-center text-sm text-negative"
      data-testid="error-state"
    >
      Nepodařilo se načíst objednávky: {{ errorMessage }}
    </div>
    <div
      v-else-if="!loading && !orders.length"
      class="px-5 py-8 text-sm text-gray-5"
      data-testid="empty-state"
    >
      Žádné odchozí objednávky.
    </div>
    <div v-else class="h-full overflow-auto">
      <table class="w-full whitespace-nowrap text-sm" data-testid="orders-table">
        <thead>
          <tr class="text-left text-xs text-gray-5">
            <th v-for="column in visibleColumns" :key="column.key" class="px-3 py-2 font-medium">
              {{ column.label }}
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="order in orders" :key="order.code" data-testid="order-row">
            <td v-for="column in visibleColumns" :key="column.key" class="px-3 py-1.5">
              <router-link
                v-if="column.key === 'code'"
                :to="{ name: 'outboundOrderDetail', params: { code: order.code } }"
                class="link"
              >
                {{ order.code }}
              </router-link>
              <OutboundOrderStateBadge v-else-if="column.key === 'state'" :state="order.state" />
              <ExpeditionDate
                v-else-if="column.key === 'expeditionDate'"
                :date="order.expedition_date"
                :actual="order.expedition_date_actual"
              />
              <template v-else>{{ orderCell(order, column.key) }}</template>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </ForegroundPanel>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesOutboundOrdersGetOutboundOrders,
  type OutboundOrderSchema,
} from '@/client'
import ForegroundPanel from '@/components/ForegroundPanel.vue'
import ExpeditionDate from '@/components/order/ExpeditionDate.vue'
import OutboundOrderStateBadge from '@/components/order/OutboundOrderStateBadge.vue'
import { useLocalStorage } from '@vueuse/core'
import { computed, onMounted, ref, watch } from 'vue'
import {
  DEFAULT_ORDERS_LIST_CONFIG,
  ORDERS_LIST_COLUMNS,
  normalizeOrdersListConfig,
  orderCell,
  toOrdering,
  type OrdersListConfig,
} from './outbound-orders-list'
import OutboundOrdersListSettings from './OutboundOrdersListSettings.vue'

const storage = useLocalStorage('dashboard-outbound-orders-list', DEFAULT_ORDERS_LIST_CONFIG)
const config = computed<OrdersListConfig>({
  get: () => normalizeOrdersListConfig(storage.value),
  set: (value) => (storage.value = value),
})
const visibleColumns = computed(() =>
  ORDERS_LIST_COLUMNS.filter((column) => config.value.columns.includes(column.key)),
)

const loading = ref(true)
const errorMessage = ref<string | null>(null)
const orders = ref<OutboundOrderSchema[]>([])

const fetchOrders = async () => {
  loading.value = true
  errorMessage.value = null
  try {
    const result = await warehouseApiRoutesOutboundOrdersGetOutboundOrders({
      query: { page: 1, page_size: config.value.limit, ordering: toOrdering(config.value) },
    })
    if (!result.response.ok || !result.data) {
      throw new Error(result.response.statusText || 'Zkuste obnovit stránku.')
    }
    orders.value = result.data.data
  } catch (error) {
    orders.value = []
    errorMessage.value = error instanceof Error ? error.message : 'Zkuste obnovit stránku.'
  } finally {
    loading.value = false
  }
}

onMounted(fetchOrders)
watch(
  [() => config.value.limit, () => config.value.sortBy, () => config.value.sortDesc],
  fetchOrders,
)
</script>
