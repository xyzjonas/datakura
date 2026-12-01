<template>
  <ForegroundPanel no-padding class="relative h-full min-h-40 overflow-hidden">
    <div class="pointer-events-none absolute inset-x-0 bottom-0 opacity-60">
      <AreaChart
        :data="chartData"
        :categories="categories"
        :height="96"
        :width="'100%'"
        x-label="Month"
        y-label="Amount"
        hide-legend
        hide-x-axis
        hide-y-axis
      />
    </div>

    <div class="relative flex flex-col gap-1 p-5">
      <span class="text-xs font-semibold uppercase tracking-wide text-gray-5">{{ title }}</span>
      <h2 class="text-3xl font-semibold" data-testid="monthly-current">
        {{ metric ? formatCurrency(metric.current, metric.currency) : '—' }}
      </h2>
      <span class="text-sm text-gray-5" data-testid="monthly-previous">
        <template v-if="metric">
          Minulý měsíc: {{ formatCurrency(metric.previous, metric.currency) }}
        </template>
        <template v-else-if="loading">Načítám…</template>
      </span>
    </div>

    <q-inner-loading :showing="loading">
      <q-spinner color="primary" size="32px" />
    </q-inner-loading>

    <div
      v-if="errorMessage"
      class="absolute inset-0 grid content-center rounded bg-white/80 px-6 text-center dark:bg-dark/80"
    >
      <span class="text-sm font-semibold text-negative">Nepodařilo se načíst {{ title }}</span>
      <span class="mt-1 text-xs text-gray-6">{{ errorMessage }}</span>
    </div>
  </ForegroundPanel>
</template>

<script setup lang="ts">
import type { MonthlyMetricSchema } from '@/client'
import { formatCurrency } from '@/utils/format-number'
import { computed } from 'vue'
import { AreaChart } from 'vue-chrts'
import ForegroundPanel from '../ForegroundPanel.vue'

const props = defineProps<{
  title: string
  metric: MonthlyMetricSchema | null
  loading?: boolean
  errorMessage?: string | null
  color: string
}>()

const chartData = computed(() =>
  (props.metric?.series ?? []).map((point) => ({
    label: new Date(point.month).toLocaleDateString('cs-CZ', { month: 'short', year: '2-digit' }),
    value: Number.parseFloat(point.value),
  })),
)

const categories = computed(() => ({
  value: { name: props.title, color: props.color },
}))
</script>
