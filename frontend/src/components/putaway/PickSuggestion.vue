<template>
  <div class="text-sm flex flex-wrap items-center gap-3" data-test="pick-suggestion">
    <q-icon name="sym_o_pin_drop" color="primary" size="sm" />
    <span v-if="item.location" class="font-medium" data-test="suggested-location">
      {{ item.location.warehouse_name }} / {{ item.location.code }}
    </span>
    <WarehouseItemTypeBadgeGroup :item="item" />
    <WarehouseItemLink :item-id="item.id" />
  </div>
</template>

<script setup lang="ts">
import type { WarehouseItemSchema } from '@/client'
import WarehouseItemLink from '../links/WarehouseItemLink.vue'
import WarehouseItemTypeBadgeGroup from '../warehouse/WarehouseItemTypeBadgeGroup.vue'

/** The warehouse item a výdejka row is planned to be picked from (picking itinerary). */
defineProps<{ item: WarehouseItemSchema }>()
</script>
