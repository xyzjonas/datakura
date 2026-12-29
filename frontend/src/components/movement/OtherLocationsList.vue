<template>
  <div
    v-if="rows.length"
    class="rounded border border-gray-3 p-2 text-sm min-w-0"
    data-test="other-locations"
  >
    <div class="text-xs text-muted mb-1">Další místa s touto položkou</div>
    <ul class="max-h-40 overflow-y-auto m-0 p-0 list-none">
      <li
        v-for="row in rows"
        :key="`${row.code}|${row.unit}`"
        class="flex justify-between gap-3"
        data-test="other-location-row"
      >
        <span class="font-semibold break-all">{{ row.code }}</span>
        <span class="whitespace-nowrap">{{ row.amount }} {{ row.unit }}</span>
      </li>
    </ul>
  </div>
</template>

<script setup lang="ts">
import {
  type WarehouseItemSchema,
  warehouseApiRoutesProductGetProductWarehouseInfo,
} from '@/client'
import { otherLocations } from '@/utils/transfer-flow'
import { computed, ref, watch } from 'vue'

const props = defineProps<{
  productCode: string | null | undefined
  excludeLocationCode?: string | null
  batchId?: number | null
}>()

const items = ref<WarehouseItemSchema[]>([])

watch(
  () => props.productCode,
  async (code) => {
    items.value = []
    if (!code) return
    try {
      const res = await warehouseApiRoutesProductGetProductWarehouseInfo({
        path: { product_code: code },
      })
      if (code !== props.productCode) return
      items.value = (res.data?.data ?? []).flatMap((wh) => wh.locations.flatMap((loc) => loc.items))
    } catch {
      items.value = [] // never block the move because of this preview
    }
  },
  { immediate: true },
)

const rows = computed(() =>
  otherLocations(items.value, {
    excludeLocationCode: props.excludeLocationCode,
    batchId: props.batchId,
  }),
)
</script>
