<template>
  <OrderItemsList
    v-model:items="items"
    :readonly="readonly"
    columns-class="grid-cols-6"
    @add-item="emit('addItem')"
    @reorder-item="(itemIndex, newIndex) => emit('reorderItem', itemIndex, newIndex)"
  >
    <template #header>
      <div>Množství</div>
      <div>{{ incognitoMode || !canSeeCosts ? '' : 'Nákupní cena' }}</div>
      <div>Prodejní cena</div>
      <div>{{ canSeeCosts ? 'Marže' : '' }}</div>
      <div>Celkem</div>
      <div>Akce</div>
    </template>
    <template #row="{ item, index }">
      <OutboundOrderItemRowCompact
        v-model:item="items[index]"
        :readonly="readonly"
        :currency="currency"
        :base-currency="baseCurrency"
        :exchange-rate="exchangeRate"
        :order-code="orderCode"
        :customer-code="customerCode"
        :requires-own-codes="requiresOwnCodes"
        @remove="emit('removeItem', item.index)"
      />
    </template>
  </OrderItemsList>
</template>

<script setup lang="ts">
import { useCostVisibility } from '@/composables/use-cost-visibility'
import type { OutboundOrderItemSchema } from '@/client'
import { useAppSettings } from '@/composables/use-app-settings'
import OrderItemsList from './OrderItemsList.vue'
import OutboundOrderItemRowCompact from './OutboundOrderItemRowCompact.vue'

const { canSeeCosts } = useCostVisibility()
const emit = defineEmits<{
  (e: 'removeItem', itemIndex: number): void
  (e: 'addItem'): void
  (e: 'reorderItem', itemIndex: number, newIndex: number): void
}>()

defineProps<{
  /** Document currency */
  currency: string
  baseCurrency: string
  exchangeRate: number
  readonly?: boolean
  orderCode: string
  customerCode?: string
  requiresOwnCodes?: boolean
}>()

const { incognitoMode } = useAppSettings()

const items = defineModel<OutboundOrderItemSchema[]>('items', { default: [] })
</script>
