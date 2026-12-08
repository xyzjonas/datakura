<template>
  <div v-if="reserved > 0" class="flex items-center gap-2" data-test="reserved-badge">
    <q-badge color="negative" class="py-1" data-test="reserved-label">
      {{ fullyReserved ? 'REZERVOVÁNO' : 'ČÁSTEČNĚ REZERVOVÁNO' }}
    </q-badge>
    <span class="text-xs text-gray-6" data-test="reserved-free">
      volné: {{ free }} {{ item.unit_of_measure }}
    </span>
  </div>
</template>

<script setup lang="ts">
import type { WarehouseItemSchema } from '@/client'
import { round } from '@/utils/round'
import { computed } from 'vue'

/** "Reserved" marker of stock planned for not yet picked výdejka rows (renders nothing otherwise). */
const props = defineProps<{
  item: Pick<WarehouseItemSchema, 'amount' | 'unit_of_measure' | 'reserved_amount' | 'free_amount'>
}>()

const reserved = computed(() => props.item.reserved_amount ?? 0)
const free = computed(() =>
  round(props.item.free_amount ?? Math.max(props.item.amount - reserved.value, 0)),
)
const fullyReserved = computed(() => free.value <= 0)
</script>
