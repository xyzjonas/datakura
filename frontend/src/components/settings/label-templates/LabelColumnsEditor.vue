<template>
  <div class="flex flex-col gap-2">
    <q-toggle v-model="columns" label="Dva sloupce" dense data-test="columns-toggle" />
    <template v-if="columns">
      <p class="m-0 text-xs font-medium text-muted">Levý sloupec</p>
      <LabelSectionEditor v-model="left" :options="options" data-test="left-column" />
      <p class="m-0 text-xs font-medium text-muted">Pravý sloupec</p>
      <LabelSectionEditor v-model="right" :options="options" data-test="right-column" />
    </template>
    <LabelSectionEditor v-else v-model="left" :options="options" />
  </div>
</template>

<script setup lang="ts">
import type { CatalogFieldSchema, LayoutFieldSchema } from '@/client'
import { watch } from 'vue'
import LabelSectionEditor from './LabelSectionEditor.vue'

defineProps<{ options: CatalogFieldSchema[] }>()
const left = defineModel<LayoutFieldSchema[]>('left', { required: true })
const right = defineModel<LayoutFieldSchema[]>('right', { required: true })
const columns = defineModel<boolean>('columns', { required: true })

// the API rejects a right column of a section that has no columns
watch(columns, (on) => {
  if (!on && right.value.length) right.value = []
})
</script>
