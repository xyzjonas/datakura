<template>
  <div class="flex items-start gap-2 flex-wrap">
    <DateRangeFilter v-model="paidRange" placeholder="Datum úhrady" />
    <q-select
      v-model="paidState"
      :options="stateOptions"
      label="Stav úhrady"
      dense
      outlined
      emit-value
      map-options
      class="min-w-[160px]"
      data-test="paid-state"
    />
    <PaidPeriodSelect v-model:month="paidMonth" v-model:year="paidYear" />
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import DateRangeFilter from '@/components/common/DateRangeFilter.vue'
import type { InvoiceFilters } from '@/composables/query/use-invoices-query'
import PaidPeriodSelect from './PaidPeriodSelect.vue'

const filters = defineModel<InvoiceFilters>({ required: true })

/** Two-way binding of one filter field (the model is replaced, never mutated). */
const field = <K extends keyof InvoiceFilters>(key: K) =>
  computed<InvoiceFilters[K]>({
    get: () => filters.value[key],
    set: (value) => (filters.value = { ...filters.value, [key]: value }),
  })

const paidRange = field('paidRange')
const paidState = field('paidState')
const paidMonth = field('paidMonth')
const paidYear = field('paidYear')

const stateOptions = [
  { label: 'Všechny', value: null },
  { label: 'Neuhrazené', value: 'unpaid' },
  { label: 'Uhrazené', value: 'paid' },
  { label: 'Po splatnosti', value: 'overdue' },
]
</script>
