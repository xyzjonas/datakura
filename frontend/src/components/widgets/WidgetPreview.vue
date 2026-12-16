<template>
  <div
    class="flex h-full min-h-16 flex-col gap-2 rounded border border-dashed border-gray-4 bg-gray-1/60 p-3 dark:border-dark-3 dark:bg-dark-7/40"
    data-testid="widget-preview"
  >
    <div class="flex items-center gap-2 text-sm font-semibold">
      <q-icon :name="widget?.icon ?? 'sym_o_widgets'" size="20px" class="text-primary" />
      <span class="truncate">{{ widget?.label ?? widgetKey }}</span>
    </div>
    <div class="h-2 w-3/4 rounded bg-gray-3/70 dark:bg-dark-4" />
    <div class="h-2 w-1/2 rounded bg-gray-3/70 dark:bg-dark-4" />
    <div class="mt-auto flex h-1/3 min-h-6 items-end gap-1">
      <div
        v-for="height in BARS"
        :key="height"
        class="flex-1 rounded-t bg-primary/20"
        :style="{ height: `${height}%` }"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { getDashboardWidget } from './dashboard-widgets'

const props = defineProps<{ widgetKey: string }>()

const BARS = [35, 60, 45, 80, 55, 90, 70]
const widget = computed(() => getDashboardWidget(props.widgetKey))
</script>
