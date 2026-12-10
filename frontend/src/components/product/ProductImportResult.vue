<template>
  <div class="flex flex-col gap-2" data-test="result">
    <div class="flex gap-4 text-sm">
      <span
        >Vytvořeno: <strong data-test="created">{{ result.created }}</strong></span
      >
      <span
        >Upraveno: <strong data-test="updated">{{ result.updated }}</strong></span
      >
      <span
        >Beze změny: <strong data-test="unchanged">{{ result.unchanged }}</strong></span
      >
      <span :class="result.failed ? 'text-negative' : ''">
        Chyby: <strong data-test="failed">{{ result.failed }}</strong>
      </span>
    </div>
    <q-markup-table v-if="result.errors.length" flat dense class="max-h-64 overflow-auto">
      <thead>
        <tr>
          <th class="text-left">Řádek</th>
          <th class="text-left">Kód</th>
          <th class="text-left">Důvod</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="error in result.errors" :key="error.row" data-test="error-row">
          <td>{{ error.row }}</td>
          <td>{{ error.code }}</td>
          <td>{{ error.message }}</td>
        </tr>
      </tbody>
    </q-markup-table>
  </div>
</template>

<script setup lang="ts">
import type { ProductSpreadsheetResultSchema } from '@/client'

defineProps<{ result: ProductSpreadsheetResultSchema }>()
</script>
