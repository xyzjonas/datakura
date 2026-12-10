<template>
  <div class="flex flex-col gap-1">
    <div class="flex items-center gap-2">
      <q-toggle v-model="model.enabled" dense data-test="order-header-enabled" />
      <div class="text-sm font-semibold">Hlavička objednávky</div>
    </div>
    <p class="m-0 text-xs text-muted">
      Řádek před položkami každé objednávky. Hodnoty se počítají z řádků faktury.
    </p>
    <div v-if="model.enabled" class="flex flex-col gap-2">
      <q-btn-toggle
        v-model="model.align"
        dense
        no-caps
        unelevated
        toggle-color="primary"
        data-test="order-header-align"
        :options="alignOptions"
      />
      <FieldListEditor v-model="model.fields" :options="options" />
    </div>
  </div>
</template>

<script setup lang="ts">
import type { CatalogFieldSchema, OrderHeaderBlockSchema } from '@/client'
import FieldListEditor from './FieldListEditor.vue'

defineProps<{ options: CatalogFieldSchema[] }>()
const alignOptions = [
  { label: 'Vlevo', value: 'left' },
  { label: 'Vpravo', value: 'right' },
  { label: 'Roztáhnout', value: 'between' },
]
const model = defineModel<Required<OrderHeaderBlockSchema>>({ required: true })
</script>
