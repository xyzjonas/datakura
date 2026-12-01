<template>
  <div v-if="batch" class="flex flex-col gap-3 flex-1">
    <q-breadcrumbs class="mb-2">
      <q-breadcrumbs-el label="Domů" :to="{ name: 'home' }" />
      <q-breadcrumbs-el label="Šarže" :to="{ name: 'batches' }" />
      <q-breadcrumbs-el :label="code" />
    </q-breadcrumbs>

    <ForegroundPanel class="flex flex-col gap-2" data-test="batch-detail">
      <span class="text-gray-5 flex items-center gap-1">
        <q-icon name="sym_o_barcode" size="18px" /> ŠARŽE
      </span>
      <h1 class="text-primary" data-test="batch-code">{{ code }}</h1>
      <p v-if="batch.description" class="text-gray-6 whitespace-pre-line">
        {{ batch.description }}
      </p>
    </ForegroundPanel>

    <ForegroundPanel>
      <div class="flex items-center justify-between mb-3">
        <h2>Skladem v této šarži</h2>
        <span class="text-gray-5 text-sm" data-test="items-count">{{ items.length }} pol.</span>
      </div>
      <WarehouseItemsTable
        :items="items"
        hide-batch
        no-data-label="Žádné zboží z této šarže není skladem"
      />
    </ForegroundPanel>
  </div>
  <ForegroundPanel v-else class="grid justify-center w-full content-center text-center">
    <span class="text-5xl text-gray-5">404</span>
    <span class="text-lg text-gray-5">ŠARŽE NENALEZENA</span>
  </ForegroundPanel>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesPackagingGetBatch,
  warehouseApiRoutesPackagingGetBatchItems,
  type WarehouseItemSchema,
} from '@/client'
import ForegroundPanel from '@/components/ForegroundPanel.vue'
import WarehouseItemsTable from '@/components/warehouse/WarehouseItemsTable.vue'
import { useApi } from '@/composables/use-api'

const props = defineProps<{ id: string }>()

const { onResponse } = useApi()

const [batchResponse, itemsResponse] = await Promise.all([
  warehouseApiRoutesPackagingGetBatch({ path: { batch_id: Number(props.id) } }),
  warehouseApiRoutesPackagingGetBatchItems({ path: { batch_id: Number(props.id) } }),
])

const batch = onResponse(batchResponse, { hideNotification: true })?.data
const items: WarehouseItemSchema[] =
  onResponse(itemsResponse, { hideNotification: true })?.data ?? []
const code = batch?.primary_barcode?.code ?? `#${props.id}`
</script>
