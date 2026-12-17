<template>
  <span
    v-if="profit !== null && profit !== undefined"
    class="inline-flex items-center px-1.5 py-0.5 text-sm font-semibold tabular-nums rounded"
    :class="
      profit >= 0
        ? 'text-green-7 bg-green-1 dark:(text-green-4 bg-green-9/30)'
        : 'text-red-7 bg-red-1 dark:(text-red-4 bg-red-9/30)'
    "
    :data-test="profit >= 0 ? 'item-profit' : 'item-loss'"
  >
    {{ profit > 0 ? '+' : '' }}{{ formatted }}
  </span>
</template>

<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ profit?: number | null }>()

const formatted = computed(() =>
  new Intl.NumberFormat('cs-CZ', { maximumFractionDigits: 2 }).format(props.profit ?? 0),
)
</script>
