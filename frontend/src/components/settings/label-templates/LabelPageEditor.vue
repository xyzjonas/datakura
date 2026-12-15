<template>
  <LayoutBlock title="Štítek">
    <div class="grid grid-cols-2 gap-2">
      <q-input
        v-for="f in sizes"
        :key="f.key"
        :model-value="model[f.key]"
        type="number"
        :min="f.min"
        :max="f.max"
        suffix="mm"
        outlined
        dense
        hide-bottom-space
        :label="f.label"
        :data-test="f.key"
        @update:model-value="set(f.key, $event)"
      />
    </div>
    <q-btn-toggle
      v-model="model.dpi"
      :options="dpis"
      unelevated
      dense
      toggle-color="primary"
      color="grey-3"
      text-color="dark"
      data-test="dpi"
    />
    <p class="m-0 text-xs text-muted">
      Rozlišení tiskárny - náhled i tisk se počítají v bodech tiskárny, 1 mm = dpi / 25,4 bodu.
    </p>
    <div class="text-sm font-semibold">Svislé zarovnání</div>
    <q-btn-toggle
      v-model="model.valign"
      :options="valigns"
      unelevated
      dense
      toggle-color="primary"
      color="grey-3"
      text-color="dark"
      data-test="valign"
    />
  </LayoutBlock>
</template>

<script setup lang="ts">
import type { LabelPageSchema } from '@/client'
import LayoutBlock from '../document-templates/LayoutBlock.vue'

const model = defineModel<Required<LabelPageSchema>>({ required: true })

type SizeKey = 'width_mm' | 'height_mm' | 'margin_mm' | 'barcode_height_mm'
const sizes: { key: SizeKey; label: string; min: number; max: number }[] = [
  { key: 'width_mm', label: 'Šířka', min: 10, max: 200 },
  { key: 'height_mm', label: 'Výška', min: 10, max: 200 },
  { key: 'margin_mm', label: 'Okraj', min: 0, max: 20 },
  { key: 'barcode_height_mm', label: 'Výška kódu', min: 3, max: 60 },
]
const dpis = [203, 300, 600].map((dpi) => ({ label: `${dpi} dpi`, value: dpi }))
const valigns = [
  { label: 'Nahoře', value: 'top', icon: 'sym_o_vertical_align_top' },
  { label: 'Na střed', value: 'middle', icon: 'sym_o_vertical_align_center' },
  { label: 'Dole', value: 'bottom', icon: 'sym_o_vertical_align_bottom' },
  { label: 'Roztáhnout', value: 'between', icon: 'sym_o_vertical_distribute' },
]

// empty / non-numeric input keeps the last value (the API rejects it)
const set = (key: SizeKey, value: string | number | null) => {
  const n = Math.round(Number(value))
  if (value !== '' && value !== null && Number.isFinite(n)) model.value[key] = n
}
</script>
