<template>
  <div class="flex flex-col gap-3 flex-1 min-w-0" data-test="mobile-order-list">
    <div class="flex items-center justify-between gap-2">
      <h1 class="text-2xl font-bold">{{ title }}</h1>
      <div class="flex items-center gap-2">
        <ShowCompletedToggle v-if="kind === 'outbound'" v-model="showCompleted" />
        <IncludeAllToggle v-model="includeAll" />
        <HideManufacturingToggle v-model="hideManufacturing" />
      </div>
    </div>

    <q-input
      v-model.trim="search"
      outlined
      clearable
      :debounce="300"
      :placeholder="searchPlaceholder"
      clear-icon="sym_o_close"
      input-class="text-lg"
      hide-bottom-space
      data-test="mobile-order-search"
    >
      <template #prepend><q-icon name="sym_o_search" /></template>
    </q-input>

    <div class="relative flex flex-col gap-2 min-h-24">
      <MobileWarehouseOrderCard
        v-for="order in orders"
        :key="order.code"
        :order="order"
        :kind="kind"
      />
      <div
        v-if="!loading && orders.length === 0"
        class="text-center text-base text-muted py-8"
        data-test="mobile-order-empty"
      >
        {{ emptyLabel }}
      </div>
      <q-inner-loading :showing="loading" />
    </div>

    <MobilePager v-model="page" :pages="pages" />
  </div>
</template>

<script setup lang="ts">
import type { InboundWarehouseOrderSchema, OutboundWarehouseOrderSchema } from '@/client'
import IncludeAllToggle from '../common/IncludeAllToggle.vue'
import ShowCompletedToggle from '../common/ShowCompletedToggle.vue'
import HideManufacturingToggle from '../warehouse/HideManufacturingToggle.vue'
import MobilePager from './MobilePager.vue'
import MobileWarehouseOrderCard from './MobileWarehouseOrderCard.vue'

defineProps<{
  kind: 'inbound' | 'outbound'
  title: string
  searchPlaceholder: string
  emptyLabel: string
  orders: (InboundWarehouseOrderSchema | OutboundWarehouseOrderSchema)[]
  loading: boolean
  pages: number
}>()

const page = defineModel<number>('page', { required: true })
const search = defineModel<string>('search', { required: true })
const hideManufacturing = defineModel<boolean>('hideManufacturing', { default: false })
const includeAll = defineModel<boolean>('includeAll', { default: false })
const showCompleted = defineModel<boolean>('showCompleted', { default: false })
</script>
