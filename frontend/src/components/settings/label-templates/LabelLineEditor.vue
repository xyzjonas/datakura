<template>
  <div>
    <div v-if="model" class="flex items-start gap-1" data-test="line">
      <div class="min-w-0 flex-1">
        <CompositeFieldEditor v-if="isComposite" :model-value="model" :options="options" inline />
        <FieldPartEditor
          v-else
          :model-value="model"
          :options="options"
          :hide-barcode="!barcode"
          hide-muted
        />
      </div>
      <q-btn flat dense round size="sm" icon="sym_o_close" data-test="remove" @click="model = null">
        <q-tooltip>Řádek vynechat</q-tooltip>
      </q-btn>
    </div>
    <template v-else>
      <p class="m-0 text-sm text-muted">Řádek se netiskne.</p>
      <AddValueBar
        :options="options"
        :composite="!barcode"
        @attribute="addAttribute"
        @static="addStatic"
        @composite="addComposite"
      />
    </template>
  </div>
</template>

<script setup lang="ts">
import type { CatalogFieldSchema, LayoutFieldSchema } from '@/client'
import { computed } from 'vue'
import AddValueBar from '../document-templates/AddValueBar.vue'
import CompositeFieldEditor from '../document-templates/CompositeFieldEditor.vue'
import FieldPartEditor from '../document-templates/FieldPartEditor.vue'

const props = defineProps<{
  options: CatalogFieldSchema[]
  /** The main line: a single value that may be printed as a barcode (not a composite). */
  barcode?: boolean
}>()
// one line = one attribute / static text / composite, or nothing (the line is left out)
const model = defineModel<LayoutFieldSchema | null>({ required: true })

const isComposite = computed(
  () => !!model.value && Array.isArray(model.value.parts) && !model.value.key && !model.value.text,
)

// the main line starts as a barcode with its value under it
const barcodeDefaults = () => (props.barcode ? { barcode: true, barcode_text: true } : {})

const addAttribute = (option: CatalogFieldSchema) => {
  model.value = { key: option.key, label: option.label, show_label: false, ...barcodeDefaults() }
}
const addStatic = () => {
  model.value = { text: 'text', show_label: false, ...barcodeDefaults() }
}
// the first two attributes as a start, joined by a space (the pickers change them)
const addComposite = () => {
  model.value = {
    show_label: false,
    direction: 'row',
    separator: ' ',
    parts: props.options
      .slice(0, 2)
      .map((o) => ({ key: o.key, label: o.label, show_label: false })),
  }
}
</script>
