<template>
  <LayoutBlock v-model:enabled="model.enabled" title="Místo a datum" toggleable>
    <q-input
      v-model="model.place"
      outlined
      dense
      hide-bottom-space
      label="Místo"
      hint="Za místem se vytiskne datum tisku, např. „Brno, 11. 12. 2026“"
      maxlength="200"
      data-test="when-where-place"
    />
    <q-btn-toggle
      v-model="model.align"
      :options="aligns"
      unelevated
      dense
      toggle-color="primary"
      data-test="when-where-align"
    />
  </LayoutBlock>
</template>

<script setup lang="ts">
import type { WhenWhereBlockSchema } from '@/client'
import LayoutBlock from './LayoutBlock.vue'

const model = defineModel<Required<WhenWhereBlockSchema>>({ required: true })

const aligns = [
  { value: 'left', label: 'Vlevo' },
  { value: 'middle', label: 'Uprostřed' },
  { value: 'right', label: 'Vpravo' },
]
</script>
