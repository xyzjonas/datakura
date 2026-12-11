<template>
  <LayoutBlock v-model:enabled="model.enabled" :title="title" toggleable>
    <FooterTextEditor
      v-model="model.text"
      label="Text"
      :maxlength="5000"
      :test-prefix="testPrefix"
    />
    <q-btn-toggle
      v-model="model.align"
      :options="aligns"
      unelevated
      dense
      toggle-color="primary"
      :data-test="`${testPrefix}-align`"
    />
    <div class="flex flex-wrap items-center gap-1">
      <span class="text-xs text-muted">Vložit údaj:</span>
      <q-chip
        v-for="placeholder in placeholders"
        :key="placeholder.key"
        clickable
        dense
        size="sm"
        :label="placeholder.label"
        :data-test="`${testPrefix}-placeholder-${placeholder.key}`"
        @click="insert(placeholder.key)"
      />
    </div>
  </LayoutBlock>
</template>

<script setup lang="ts">
import type { CatalogFieldSchema, TextBlockSchema } from '@/client'
import FooterTextEditor from './FooterTextEditor.vue'
import LayoutBlock from './LayoutBlock.vue'

defineProps<{
  title: string
  testPrefix: string
  placeholders: CatalogFieldSchema[]
}>()

const model = defineModel<Required<TextBlockSchema>>({ required: true })

const aligns = [
  { value: 'left', label: 'Vlevo' },
  { value: 'middle', label: 'Uprostřed' },
  { value: 'right', label: 'Vpravo' },
]

/** Appends `{{key}}` to the text (a space apart from the previous word). */
const insert = (key: string) => {
  const text = model.value.text
  const separator = text === '' || /\s$/.test(text) ? '' : ' '
  model.value.text = `${text}${separator}{{${key}}}`
}
</script>
