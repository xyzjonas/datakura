<template>
  <div class="flex-1 min-w-0 flex flex-col gap-3" data-test="mobile-home">
    <router-link
      v-for="tile in tiles"
      :key="tile.routeName"
      :to="{ name: tile.routeName }"
      class="flex items-center gap-4 rounded p-4 min-h-20 no-underline text-white active:opacity-80"
      :class="tile.color"
      data-test="mobile-home-tile"
    >
      <q-icon :name="tile.icon" size="40px" class="flex-none" />
      <span class="text-xl font-bold min-w-0 truncate">{{ tile.label }}</span>
      <q-icon name="sym_o_chevron_right" size="32px" class="ml-auto flex-none" />
    </router-link>
    <CodeSearch class="mt-auto" />
  </div>
</template>

<script setup lang="ts">
import CodeSearch from '@/components/CodeSearch.vue'

/** Landing page of the scanner layout: the daily chores one tap away. */
const tiles = [
  {
    label: 'Výdejky',
    routeName: 'warehouseOutboundOrders',
    icon: 'sym_o_output',
    color: 'bg-primary',
  },
  {
    label: 'Příjemky',
    routeName: 'warehouseInboundOrders',
    icon: 'sym_o_input',
    color: 'bg-secondary',
  },
  {
    label: 'Přesun zboží',
    routeName: 'warehouseTransfer',
    icon: 'sym_o_swap_horiz',
    color: 'bg-accent',
  },
  {
    label: 'Korekce zásob',
    routeName: 'stockAdjust',
    icon: 'sym_o_fact_check',
    color: 'bg-teal-7',
  },
  {
    label: 'Rychlý prodej',
    routeName: 'quickSell',
    icon: 'sym_o_bolt',
    color: 'bg-deep-purple-6',
  },
]
</script>
