<template>
  <div class="flex items-center gap-1">
    <q-btn
      flat
      dense
      round
      size="sm"
      :color="model.underline ? 'primary' : 'muted'"
      icon="sym_o_format_underlined"
      data-test="toggle-underline"
      @click="model.underline = !model.underline"
    >
      <q-tooltip>Podtrhnout řádek</q-tooltip>
    </q-btn>
    <q-input
      :model-value="model.margin_bottom ?? 0"
      type="number"
      min="0"
      max="100"
      outlined
      dense
      hide-bottom-space
      label="Odstup pod (px)"
      class="w-32"
      data-test="margin-bottom"
      @update:model-value="setMargin"
    />
  </div>
</template>

<script setup lang="ts">
import type { LayoutFieldSchema } from '@/client'

const model = defineModel<LayoutFieldSchema>({ required: true })

// the API accepts 0-100 px
const setMargin = (value: string | number | null) => {
  const px = Math.round(Number(value))
  model.value.margin_bottom = Number.isFinite(px) ? Math.min(100, Math.max(0, px)) : 0
}
</script>
