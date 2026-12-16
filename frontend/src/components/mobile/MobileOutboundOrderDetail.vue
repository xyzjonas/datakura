<template>
  <div class="flex flex-col gap-3 flex-1 min-w-0 max-w-full" data-test="mobile-outbound-detail">
    <div class="rounded border p-3 flex flex-col gap-2 min-w-0">
      <div class="flex items-center gap-2 min-w-0">
        <q-btn
          flat
          round
          size="md"
          icon="sym_o_arrow_back"
          aria-label="Zpět na výdejky"
          :to="{ name: 'warehouseOutboundOrders' }"
        />
        <div class="min-w-0 flex-1">
          <div class="text-xs text-muted">VÝDEJKA</div>
          <div class="text-xl font-bold leading-tight break-all" data-test="order-code">
            {{ order.code }}
          </div>
        </div>
        <QuickSellBadge v-if="order.is_quick" class="flex-none" />
        <OutboundWarehouseOrderStateBadge :state="order.state" class="flex-none" />
      </div>

      <div class="text-base break-words" data-test="customer">
        {{ order.order.customer?.name ?? '-' }}
      </div>
      <div class="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
        <span>
          Objednávka:
          <router-link
            class="link"
            :to="{ name: 'outboundOrderDetail', params: { code: order.order.code } }"
            >{{ order.order.code }}</router-link
          >
        </span>
        <span>{{ formatDateTimeLong(order.created) }}</span>
      </div>

      <div>
        <div class="text-sm font-semibold mb-1" data-test="progress-text">
          Zbývá {{ order.remaining_amount }} / {{ order.total_amount }}
        </div>
        <OrderProgress :order="order" height="20px" />
      </div>

      <q-btn
        flat
        dense
        no-caps
        color="primary"
        icon="sym_o_query_stats"
        label="Historie"
        class="self-start"
        @click="auditDialog = true"
      />
    </div>

    <MobileQuickSellPanel v-model:order="order" @closed="reload" />

    <q-btn
      outline
      no-caps
      color="primary"
      icon="sym_o_print"
      label="Tisk štítků"
      class="touch-btn"
      data-test="print-mode"
      @click="printMode = true"
    />

    <MobileOutboundItineraryBar
      v-model:order="order"
      v-model:sort="sort"
      v-model:hide-unavailable="hideUnavailable"
    />

    <div class="grid grid-cols-2 gap-2">
      <q-btn
        :outline="!showPending"
        :color="showPending ? 'primary' : 'grey-7'"
        :label="`K vychystání (${todoItems.length})`"
        no-caps
        class="touch-btn"
        data-test="toggle-pending"
        @click="showPending = !showPending"
      />
      <q-btn
        :outline="!showDone"
        :color="showDone ? 'positive' : 'grey-7'"
        :label="`Hotovo (${doneItems.length})`"
        no-caps
        class="touch-btn"
        data-test="toggle-done"
        @click="showDone = !showDone"
      />
    </div>

    <div v-if="visibleItems.length > 0" class="flex flex-col gap-2">
      <MobileOutboundItemCard
        v-for="(item, index) in visibleItems"
        :key="item.id"
        :index="index"
        :item="item"
        :warehouse-order-code="order.code"
        @updated="(next) => (order = next)"
      />
    </div>
    <div v-else class="text-center text-base text-muted py-8" data-test="empty-label">
      {{ emptyLabel }}
    </div>

    <MobileOutboundPrintMode v-model:show="printMode" :order="order" />

    <AuditLogDialog
      v-model:show="auditDialog"
      source="warehouse-outbound-order"
      :code="order.code"
      title="Historie stavu výdejky"
    />
  </div>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesWarehouseGetOutboundWarehouseOrder,
  type OutboundWarehouseOrderSchema,
} from '@/client'
import { formatDateTimeLong } from '@/utils/date'
import { activeBucket, emptyItemsLabel } from '@/utils/empty-items-label'
import { hideUnavailableRows, sortItinerary, type ItinerarySort } from '@/utils/picking-itinerary'
import { computed, ref } from 'vue'
import OrderProgress from '../OrderProgress.vue'
import QuickSellBadge from '../QuickSellBadge.vue'
import OutboundWarehouseOrderStateBadge from '../putaway/OutboundWarehouseOrderStateBadge.vue'
import AuditLogDialog from '../warehouse/AuditLogDialog.vue'
import MobileOutboundItineraryBar from './MobileOutboundItineraryBar.vue'
import MobileOutboundPrintMode from './MobileOutboundPrintMode.vue'
import MobileOutboundItemCard from './MobileOutboundItemCard.vue'
import MobileQuickSellPanel from './MobileQuickSellPanel.vue'

const order = defineModel<OutboundWarehouseOrderSchema>('order', { required: true })

/** after closing a quick sale the V and its OP changed state - refresh */
const reload = async () => {
  const response = await warehouseApiRoutesWarehouseGetOutboundWarehouseOrder({
    path: { code: order.value.code },
  })
  if (response.data) order.value = response.data.data
}

const showPending = ref(true)
const showDone = ref(true)
const auditDialog = ref(false)
const printMode = ref(false)
const sort = ref<ItinerarySort>('line')
const hideUnavailable = ref(false)

const todoItems = computed(() => {
  const pending = sortItinerary(
    order.value.order_items.filter((i) => i.pending),
    sort.value,
  )
  return hideUnavailable.value ? hideUnavailableRows(pending) : pending
})
const doneItems = computed(() =>
  order.value.order_items
    .filter((i) => !i.pending)
    .sort((a, b) => new Date(a.changed).getTime() - new Date(b.changed).getTime()),
)
const emptyLabel = computed(() =>
  emptyItemsLabel(
    'outbound',
    activeBucket(showPending.value, showDone.value),
    order.value.order_items.length > 0,
  ),
)
const visibleItems = computed(() => [
  ...(showPending.value ? todoItems.value : []),
  ...(showDone.value ? doneItems.value : []),
])
</script>
