<template>
  <div class="flex flex-col gap-3">
    <q-input
      v-model.number="options.copies"
      outlined
      type="number"
      min="1"
      max="100"
      label="Výchozí počet kopií"
      hint="Prázdné = 1"
    />

    <template v-if="printerType !== 'document'">
      <q-input
        v-model.number="options.label_width"
        outlined
        type="number"
        label="Šířka štítku (body)"
        hint="Prázdné = 600"
      />
      <q-input
        v-model.number="options.label_length"
        outlined
        type="number"
        label="Délka štítku (body)"
        hint="Prázdné = 400"
      />
      <q-input
        v-model.number="options.barcode_height"
        outlined
        type="number"
        label="Výška čárového kódu (body)"
        hint="Prázdné = 100"
      />
      <q-input
        v-model.number="options.module_width"
        outlined
        type="number"
        min="1"
        max="10"
        label="Šířka nejtenčího proužku (body)"
        hint="Prázdné = 3"
      />
    </template>

    <template v-else>
      <q-toggle v-model="options.duplex" label="Oboustranný tisk (vyžaduje PJL)" />
      <q-toggle
        v-model="options.pjl"
        label="Použít PJL hlavičku (počet kopií a duplex řeší tiskárna)"
      />
    </template>
  </div>
</template>

<script setup lang="ts">
import type { PrintOptionsSchema, PrinterCreateOrUpdateSchema } from '@/client'

const options = defineModel<PrintOptionsSchema>({ default: () => ({}) })

defineProps<{ printerType?: PrinterCreateOrUpdateSchema['printer_type'] }>()
</script>
