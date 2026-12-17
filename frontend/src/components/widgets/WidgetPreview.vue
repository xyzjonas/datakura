<template>
  <ForegroundPanel data-testid="widget-preview">
    <template #header>{{ widget?.label ?? widgetKey }} </template>
    <template #default>
      <div class="grid grid-cols-2 gap-2 h-full min-h-12">
        <div class="h-full w-full rounded-xs bg-gray-3/70 dark:bg-dark-4" />
        <div class="h-full w-full rounded-xs bg-gray-3/70 dark:bg-dark-4" />
        <div class="h-full w-full rounded-xs bg-gray-3/70 dark:bg-dark-4" />
        <div class="h-full w-full rounded-xs bg-gray-3/70 dark:bg-dark-4" />
      </div>
    </template>
  </ForegroundPanel>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { getDashboardWidget } from './dashboard-widgets'
import ForegroundPanel from '../ForegroundPanel.vue'

const props = defineProps<{ widgetKey: string }>()

const BARS = [35, 60, 45, 80, 55, 90, 70]
const widget = computed(() => getDashboardWidget(props.widgetKey))
</script>
