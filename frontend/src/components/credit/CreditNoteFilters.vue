<template>
  <div class="flex flex-wrap items-start gap-2" data-test="credit-note-filters">
    <SearchInput
      v-model="search"
      placeholder="Vyhledat dobropis"
      clearable
      :debounce="300"
      class="min-w-[240px] flex-1"
    />
    <CustomerSearchSelect
      v-model="customerFilter"
      :label="direction === 'issued' ? 'Odběratel' : 'Dodavatel'"
      dense
      placeholder="Vyhledat subjekt podle názvu, kódu, IČO nebo DIČ."
      :hint="undefined"
      :autofocus="false"
      :required="false"
      class="min-w-[260px] flex-1"
    />
    <q-select
      v-model="state"
      :options="stateOptions"
      label="Stav"
      dense
      outlined
      emit-value
      map-options
      clearable
      clear-icon="sym_o_close_small"
      class="min-w-[200px]"
      data-test="filter-state"
    />
    <q-select
      v-model="year"
      :options="yearOptions"
      label="Rok"
      dense
      outlined
      clearable
      clear-icon="sym_o_close_small"
      class="w-28"
      data-test="filter-year"
    />
    <q-btn-toggle
      v-model="yearOf"
      :options="[
        { label: 'Potvrzení', value: 'confirmed' },
        { label: 'Vytvoření', value: 'created' },
      ]"
      :disable="!year"
      dense
      unelevated
      toggle-color="primary"
      no-caps
      data-test="filter-year-of"
    />
    <q-input
      v-model="confirmedFrom"
      type="date"
      label="Potvrzeno od"
      dense
      outlined
      clearable
      clear-icon="sym_o_close_small"
      class="w-40"
      data-test="filter-confirmed-from"
    />
    <q-input
      v-model="confirmedTo"
      type="date"
      label="Potvrzeno do"
      dense
      outlined
      clearable
      clear-icon="sym_o_close_small"
      class="w-40"
      data-test="filter-confirmed-to"
    />
  </div>
</template>

<script setup lang="ts">
import type { CreditNoteDirection } from '@/client'
import CustomerSearchSelect from '@/components/selects/CustomerSearchSelect.vue'
import SearchInput from '@/components/SearchInput.vue'
import { useCreditNotesQuery } from '@/composables/query/use-credit-notes-query'
import { useCustomerFilter } from '@/composables/use-customer-filter'
import { CREDIT_NOTE_STATE_OPTIONS } from './credit-note-states'

defineProps<{ direction: CreditNoteDirection }>()

const { search, state, year, yearOf, confirmedFrom, confirmedTo } = useCreditNotesQuery()
const { customerFilter } = useCustomerFilter()

const stateOptions = CREDIT_NOTE_STATE_OPTIONS
const thisYear = new Date().getFullYear()
const yearOptions = Array.from({ length: 8 }, (_, i) => thisYear - i)
</script>
