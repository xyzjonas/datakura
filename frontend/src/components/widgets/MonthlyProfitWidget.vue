<template>
  <MonthlyMetricCard
    title="Měsíční zisk"
    :metric="metric"
    :loading="loading"
    :error-message="errorMessage"
    color="#0f9d58"
  />
</template>

<script setup lang="ts">
import { warehouseApiRoutesAnalyticsGetMonthlyProfit } from '@/client'
import MonthlyMetricCard from './MonthlyMetricCard.vue'
import { useMonthlyMetric } from './monthly-metric'

const { metric, loading, errorMessage } = useMonthlyMetric(() =>
  warehouseApiRoutesAnalyticsGetMonthlyProfit(),
)
</script>
