<template>
  <MonthlyMetricCard
    title="Měsíční obrat"
    :metric="metric"
    :loading="loading"
    :error-message="errorMessage"
    color="#1976d2"
  />
</template>

<script setup lang="ts">
import { warehouseApiRoutesAnalyticsGetMonthlyTurnover } from '@/client'
import MonthlyMetricCard from './MonthlyMetricCard.vue'
import { useMonthlyMetric } from './monthly-metric'

const { metric, loading, errorMessage } = useMonthlyMetric(() =>
  warehouseApiRoutesAnalyticsGetMonthlyTurnover(),
)
</script>
