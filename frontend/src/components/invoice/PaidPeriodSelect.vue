<template>
  <div class="flex gap-2">
    <q-select
      v-model="month"
      :options="monthOptions"
      label="Účetní období"
      dense
      outlined
      clearable
      emit-value
      map-options
      class="min-w-[170px]"
      data-test="paid-month"
    />
    <q-select
      v-model="year"
      :options="yearOptions"
      label="Rok úhrady"
      dense
      outlined
      clearable
      emit-value
      map-options
      class="min-w-[130px]"
      data-test="paid-year"
    />
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

const MONTHS_BACK = 24
const YEARS_BACK = 10

/** Accounting period (month paid), `YYYY-MM`. */
const month = defineModel<string | null>('month', { default: null })
const year = defineModel<number | null>('year', { default: null })

const monthFormat = new Intl.DateTimeFormat('cs-CZ', { month: 'long', year: 'numeric' })

const monthOptions = computed(() => {
  const now = new Date()
  return Array.from({ length: MONTHS_BACK }, (_, i) => {
    const date = new Date(now.getFullYear(), now.getMonth() - i, 1)
    const value = `${date.getFullYear()}-${`${date.getMonth() + 1}`.padStart(2, '0')}`
    return { label: monthFormat.format(date), value }
  })
})

const yearOptions = computed(() => {
  const current = new Date().getFullYear()
  return Array.from({ length: YEARS_BACK }, (_, i) => ({
    label: `${current - i}`,
    value: current - i,
  }))
})
</script>
