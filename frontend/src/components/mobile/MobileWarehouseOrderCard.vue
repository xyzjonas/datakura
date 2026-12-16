<template>
  <router-link
    :to="{ name: detailRoute, params: { code: order.code } }"
    class="block no-underline light:text-dark dark:text-light rounded border border-l-8 p-3 active:bg-gray-2 min-w-0"
    :class="completed ? 'border-l-positive' : 'border-l-orange'"
    data-test="mobile-order-card"
  >
    <div class="flex items-center justify-between gap-2">
      <span class="text-lg font-bold text-primary truncate min-w-0">{{ order.code }}</span>
      <InboundWarehouseOrderStateBadge v-if="kind === 'inbound'" :state="order.state" />
      <span v-else class="flex items-center gap-1">
        <OutboundWarehouseOrderStateBadge :state="order.state" />
        <QuickSellBadge v-if="'is_quick' in order && order.is_quick" />
      </span>
    </div>

    <div class="mt-1 text-base font-semibold truncate" data-test="mobile-order-partner">
      {{ partner?.name ?? '—' }}
    </div>

    <div class="mt-1 flex items-center justify-between gap-2 text-sm text-muted">
      <span class="truncate min-w-0" data-test="mobile-order-parent">{{ order.order.code }}</span>
      <span class="flex-none" data-test="mobile-order-created">{{
        formatDateTimeLong(order.created)
      }}</span>
    </div>

    <div class="mt-2 flex items-center gap-3">
      <OrderProgress :order="order" height="20px" class="flex-1" />
      <span class="flex-none text-base font-bold" data-test="mobile-order-remaining">
        {{ remainingLabel }}
      </span>
    </div>
  </router-link>
</template>

<script setup lang="ts">
import type { InboundWarehouseOrderSchema, OutboundWarehouseOrderSchema } from '@/client'
import { formatDateTimeLong } from '@/utils/date'
import { parentOrderPartner } from '@/utils/parent-order'
import { computed } from 'vue'
import OrderProgress from '../OrderProgress.vue'
import QuickSellBadge from '../QuickSellBadge.vue'
import InboundWarehouseOrderStateBadge from '../putaway/InboundWarehouseOrderStateBadge.vue'
import OutboundWarehouseOrderStateBadge from '../putaway/OutboundWarehouseOrderStateBadge.vue'

/**
 * Handheld-friendly card of a warehouse order: code, state, partner (supplier of a receipt,
 * customer of an issue), parent order, creation date and what is left to do.
 */
const props = defineProps<{
  order: InboundWarehouseOrderSchema | OutboundWarehouseOrderSchema
  kind: 'inbound' | 'outbound'
}>()

const detailRoute = computed(() =>
  props.kind === 'inbound' ? 'warehouseInboundOrderDetail' : 'warehouseOutboundOrderDetail',
)

// receipts of goods taken back from a customer ("vratka") have the customer as the partner
const partner = computed(() =>
  props.kind === 'inbound' ? parentOrderPartner(props.order.order) : props.order.order.customer,
)

const completed = computed(() => props.order.remaining_amount <= 0)

const remainingLabel = computed(
  () => `${props.order.remaining_amount} / ${props.order.total_amount}`,
)
</script>
