<template>
  <div class="flex items-center gap-1">
    <q-input
      v-if="!hideStyle"
      :model-value="model.font_size ?? ''"
      type="number"
      min="6"
      outlined
      dense
      hide-bottom-space
      label="Písmo (px)"
      class="w-25 mr-2"
      data-test="font-size"
      @update:model-value="setSize"
    />
    <q-input
      v-if="qr"
      :model-value="model.qr_size ?? ''"
      type="number"
      min="40"
      max="400"
      outlined
      dense
      hide-bottom-space
      label="QR (px)"
      placeholder="110"
      class="w-25 mr-2"
      data-test="qr-size"
      @update:model-value="setQrSize"
    />
    <q-btn
      flat
      dense
      round
      size="sm"
      :color="model.show_label === false ? 'muted' : 'primary'"
      :icon="model.show_label === false ? 'sym_o_label_off' : 'sym_o_label'"
      data-test="toggle-label"
      @click="model.show_label = model.show_label === false"
    >
      <q-tooltip>{{
        model.show_label === false ? 'Popisek skrytý' : 'Popisek zobrazen'
      }}</q-tooltip>
    </q-btn>
    <q-btn
      v-if="!hideStyle"
      flat
      dense
      round
      size="sm"
      :color="model.bold ? 'primary' : 'muted'"
      icon="sym_o_format_bold"
      data-test="toggle-bold"
      @click="model.bold = !model.bold"
    >
      <q-tooltip>Tučně</q-tooltip>
    </q-btn>
    <q-btn
      v-if="!hideMuted"
      flat
      dense
      round
      size="sm"
      :color="model.muted ? 'primary' : 'muted'"
      icon="sym_o_opacity"
      data-test="toggle-muted"
      @click="model.muted = !model.muted"
    >
      <q-tooltip>Potlačeně (šedě)</q-tooltip>
    </q-btn>
    <template v-if="!hideBarcode">
      <q-btn
        flat
        dense
        round
        size="sm"
        :color="model.barcode ? 'primary' : 'muted'"
        icon="sym_o_barcode"
        data-test="toggle-barcode"
        @click="model.barcode = !model.barcode"
      >
        <q-tooltip>Vytisknout jako čárový kód</q-tooltip>
      </q-btn>
      <q-btn
        v-if="model.barcode"
        flat
        dense
        round
        size="sm"
        :color="model.barcode_text ? 'primary' : 'muted'"
        icon="sym_o_subtitles"
        data-test="toggle-barcode-text"
        @click="model.barcode_text = !model.barcode_text"
      >
        <q-tooltip>Text pod čárovým kódem</q-tooltip>
      </q-btn>
    </template>
  </div>
</template>

<script setup lang="ts">
import type { LayoutPartSchema } from '@/client'

// the label editor has no gray, no per-part weight / size and the barcode on one line only
// `qr` shows the QR size input (QR attributes only)
defineProps<{
  hideBarcode?: boolean
  hideMuted?: boolean
  hideStyle?: boolean
  qr?: boolean
}>()
// a single value or a composite - both carry the same options
const model = defineModel<LayoutPartSchema>({ required: true })

// empty = inherit, the API accepts 6-72 px
const setSize = (value: string | number | null) => {
  const size = Number(value)
  model.value.font_size = value === '' || value === null || !size ? null : size
}

// empty = default size, the API accepts 40-400 px
const setQrSize = (value: string | number | null) => {
  const size = Number(value)
  model.value.qr_size = value === '' || value === null || !size ? null : size
}
</script>
