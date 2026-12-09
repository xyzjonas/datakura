<template>
  <LayoutBlock v-model:enabled="model.enabled" :title="heading" toggleable>
    <FieldListEditor v-model="model.fields" :options="options" row-style />
  </LayoutBlock>
</template>

<script setup lang="ts">
import type { CatalogFieldSchema, PartyBlockSchema } from '@/client'
import FieldListEditor from './FieldListEditor.vue'
import LayoutBlock from './LayoutBlock.vue'

defineProps<{ heading: string; options: CatalogFieldSchema[] }>()
const model = defineModel<Required<PartyBlockSchema>>({ required: true })
</script>
