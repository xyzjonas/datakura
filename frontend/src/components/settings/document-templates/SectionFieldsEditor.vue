<template>
  <div v-for="section in sections" :key="section.key" class="flex flex-col gap-1">
    <div class="text-sm font-semibold">{{ section.label }}</div>
    <FieldListEditor v-model="model[section.key]" :options="options" row-style />
  </div>
</template>

<script setup lang="ts">
import type { CatalogFieldSchema, LayoutFieldSchema } from '@/client'
import FieldListEditor from './FieldListEditor.vue'

/** Three lists of attributes printed side by side: left, middle and right. */
type Sections = Record<'left' | 'middle' | 'right', LayoutFieldSchema[]>

defineProps<{ options: CatalogFieldSchema[] }>()
const model = defineModel<Sections>({ required: true })

const sections = [
  { key: 'left', label: 'Vlevo' },
  { key: 'middle', label: 'Uprostřed' },
  { key: 'right', label: 'Vpravo' },
] as const
</script>
