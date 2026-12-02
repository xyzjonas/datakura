<template>
  <div class="min-w-0" data-test="line">
    <CompositeFieldEditor v-if="isComposite" v-model="model" :options="options" inline />
    <FieldPartEditor
      v-else
      v-model="model"
      :options="options"
      :hide-barcode="!barcode"
      hide-muted
    />
  </div>
</template>

<script setup lang="ts">
import type { CatalogFieldSchema, LayoutFieldSchema } from '@/client'
import { computed } from 'vue'
import CompositeFieldEditor from '../document-templates/CompositeFieldEditor.vue'
import FieldPartEditor from '../document-templates/FieldPartEditor.vue'

defineProps<{
  options: CatalogFieldSchema[]
  /** A line of the main section: a single value that may be printed as a barcode. */
  barcode?: boolean
}>()
// one line = one attribute / static text / composite
const model = defineModel<LayoutFieldSchema>({ required: true })

const isComposite = computed(
  () => Array.isArray(model.value.parts) && !model.value.key && !model.value.text,
)
</script>
