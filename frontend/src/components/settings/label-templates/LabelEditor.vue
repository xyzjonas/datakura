<template>
  <div class="flex flex-col gap-2">
    <LayoutBlock v-for="section in sections" :key="section.key" :title="section.title">
      <p class="m-0 text-xs text-muted">{{ section.hint }}</p>
      <LabelSectionEditor
        v-model="model[section.key]"
        :options="catalog.fields"
        :barcode="section.barcode"
      />
    </LayoutBlock>
    <LabelPageEditor v-model="model.page" />
  </div>
</template>

<script setup lang="ts">
import type { LabelCatalogSchema } from '@/client'
import LayoutBlock from '../document-templates/LayoutBlock.vue'
import LabelSectionEditor from './LabelSectionEditor.vue'
import LabelPageEditor from './LabelPageEditor.vue'
import type { LabelLayout, LabelSectionName } from './types'

defineProps<{ catalog: LabelCatalogSchema }>()
const model = defineModel<LabelLayout>({ required: true })

const sections: { key: LabelSectionName; title: string; hint: string; barcode?: boolean }[] = [
  { key: 'top', title: 'Horní část', hint: 'Řádky textu nad čárovým kódem. Písmo v bodech (pt).' },
  {
    key: 'middle',
    title: 'Hlavní část (čárový kód)',
    hint: 'Hodnoty vytištěné jako čárový kód Code 128, volitelně s textem pod nimi.',
    barcode: true,
  },
  {
    key: 'bottom',
    title: 'Dolní část',
    hint: 'Řádky textu pod čárovým kódem. Písmo v bodech (pt).',
  },
]
</script>
