<template>
  <div class="flex flex-col gap-2" data-test="result">
    <div class="flex flex-wrap gap-4 text-sm">
      <span
        >Upraveno: <strong data-test="updated">{{ result.updated }}</strong></span
      >
      <span
        >Beze změny: <strong data-test="unchanged">{{ result.unchanged }}</strong></span
      >
      <span
        >Přeskočeno: <strong data-test="skipped">{{ result.skipped }}</strong></span
      >
      <span :class="result.failed ? 'text-negative' : ''">
        Chyby: <strong data-test="failed">{{ result.failed }}</strong>
      </span>
    </div>
    <q-markup-table v-if="result.errors.length" flat dense class="max-h-64 overflow-auto">
      <thead>
        <tr>
          <th class="text-left">Kód</th>
          <th class="text-left">Důvod</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="error in result.errors" :key="error.code" data-test="error-row">
          <td>{{ error.code }}</td>
          <td>{{ error.message }}</td>
        </tr>
      </tbody>
    </q-markup-table>
  </div>
</template>

<script setup lang="ts">
import type { ProductBasePriceResultSchema } from '@/client'

defineProps<{ result: ProductBasePriceResultSchema }>()
</script>
