<template>
  <div class="flex flex-col gap-1">
    <div class="flex items-center gap-2">
      <q-toggle v-model="model.enabled" dense data-test="order-header-enabled" />
      <div class="text-sm font-semibold">Hlavička objednávky</div>
    </div>
    <p class="m-0 text-xs text-muted">
      Řádek před položkami každé objednávky. Hodnoty se počítají z řádků faktury.
    </p>
    <div v-if="model.enabled">
      <FieldListEditor v-model="model.fields" :options="options" />
    </div>
  </div>
</template>

<script setup lang="ts">
import type { CatalogFieldSchema, OrderHeaderBlockSchema } from '@/client'
import FieldListEditor from './FieldListEditor.vue'

defineProps<{ options: CatalogFieldSchema[] }>()
const model = defineModel<Required<OrderHeaderBlockSchema>>({ required: true })
</script>
