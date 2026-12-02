<template>
  <div class="flex flex-col gap-2">
    <ListRow
      v-for="(line, index) in model"
      :key="index"
      :index="index"
      :count="model.length"
      data-test="section-line"
      @move="move(index, $event)"
      @remove="remove(index)"
    >
      <LabelLineEditor v-model="model[index]!" :options="options" :barcode="barcode" />
    </ListRow>
    <p v-if="!model.length" class="m-0 text-sm text-muted">Nic se netiskne.</p>
    <p v-if="full" class="m-0 text-xs text-muted">Více řádků už přidat nelze.</p>
    <AddValueBar
      v-else
      :options="options"
      :composite="!barcode"
      @attribute="addAttribute"
      @static="addStatic"
      @composite="addComposite"
    />
  </div>
</template>

<script setup lang="ts">
import type { CatalogFieldSchema, LayoutFieldSchema } from '@/client'
import { computed } from 'vue'
import AddValueBar from '../document-templates/AddValueBar.vue'
import ListRow from '../document-templates/ListRow.vue'
import LabelLineEditor from './LabelLineEditor.vue'

// keep in sync with MAX_SECTION_LINES of the API
const MAX_LINES = 6

const props = defineProps<{
  options: CatalogFieldSchema[]
  /** The main section: its lines are single values that may be printed as barcodes. */
  barcode?: boolean
}>()
const model = defineModel<LayoutFieldSchema[]>({ required: true })

const full = computed(() => model.value.length >= MAX_LINES)

// a main line starts as a barcode with its value under it
const barcodeDefaults = () => (props.barcode ? { barcode: true, barcode_text: true } : {})

const append = (line: LayoutFieldSchema) => {
  model.value = [...model.value, line]
}
const addAttribute = (option: CatalogFieldSchema) =>
  append({ key: option.key, label: option.label, show_label: false, ...barcodeDefaults() })
const addStatic = () => append({ text: 'text', show_label: false, ...barcodeDefaults() })
// the first two attributes as a start, joined by a space (the pickers change them)
const addComposite = () =>
  append({
    show_label: false,
    direction: 'row',
    separator: ' ',
    parts: props.options
      .slice(0, 2)
      .map((o) => ({ key: o.key, label: o.label, show_label: false })),
  })
const remove = (index: number) => {
  model.value = model.value.filter((_, i) => i !== index)
}
const move = (index: number, by: -1 | 1) => {
  const next = [...model.value]
  const [moved] = next.splice(index, 1)
  next.splice(index + by, 0, moved!)
  model.value = next
}
</script>
