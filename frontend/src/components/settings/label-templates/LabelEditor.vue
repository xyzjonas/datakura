<template>
  <div class="flex flex-col gap-2">
    <LayoutBlock v-for="line in lines" :key="line.key" :title="line.title">
      <p class="m-0 text-xs text-muted">{{ line.hint }}</p>
      <LabelLineEditor
        v-model="model[line.key]"
        :options="catalog.fields"
        :barcode="line.barcode"
      />
    </LayoutBlock>
    <LabelPageEditor v-model="model.page" />
  </div>
</template>

<script setup lang="ts">
import type { LabelCatalogSchema } from '@/client'
import LayoutBlock from '../document-templates/LayoutBlock.vue'
import LabelLineEditor from './LabelLineEditor.vue'
import LabelPageEditor from './LabelPageEditor.vue'
import type { LabelLayout, LabelLineName } from './types'

defineProps<{ catalog: LabelCatalogSchema }>()
const model = defineModel<LabelLayout>({ required: true })

const lines: { key: LabelLineName; title: string; hint: string; barcode?: boolean }[] = [
  { key: 'top', title: 'Horní řádek', hint: 'Text nad čárovým kódem. Písmo v bodech (pt).' },
  {
    key: 'middle',
    title: 'Hlavní řádek (čárový kód)',
    hint: 'Hodnota vytištěná jako čárový kód Code 128, volitelně s textem pod ním.',
    barcode: true,
  },
  { key: 'bottom', title: 'Dolní řádek', hint: 'Text pod čárovým kódem. Písmo v bodech (pt).' },
]
</script>
