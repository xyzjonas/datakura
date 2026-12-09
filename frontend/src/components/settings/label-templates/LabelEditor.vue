<template>
  <div class="flex flex-col gap-2">
    <LayoutBlock title="Horní část">
      <p class="m-0 text-xs text-muted">Řádky textu nad čárovým kódem. Písmo v bodech (pt).</p>
      <LabelColumnsEditor
        v-model:left="model.top"
        v-model:right="model.top_right"
        v-model:columns="model.top_columns"
        :options="catalog.fields"
        data-test="top-section"
      />
    </LayoutBlock>
    <LayoutBlock title="Hlavní část (čárový kód)">
      <p class="m-0 text-xs text-muted">
        Hodnoty vytištěné jako čárový kód Code 128, volitelně s textem pod nimi.
      </p>
      <LabelSectionEditor v-model="model.middle" :options="catalog.fields" barcode />
    </LayoutBlock>
    <LayoutBlock title="Dolní část">
      <p class="m-0 text-xs text-muted">Řádky textu pod čárovým kódem. Písmo v bodech (pt).</p>
      <LabelColumnsEditor
        v-model:left="model.bottom"
        v-model:right="model.bottom_right"
        v-model:columns="model.bottom_columns"
        :options="catalog.fields"
        data-test="bottom-section"
      />
    </LayoutBlock>
    <LabelPageEditor v-model="model.page" />
  </div>
</template>

<script setup lang="ts">
import type { LabelCatalogSchema } from '@/client'
import LayoutBlock from '../document-templates/LayoutBlock.vue'
import LabelColumnsEditor from './LabelColumnsEditor.vue'
import LabelSectionEditor from './LabelSectionEditor.vue'
import LabelPageEditor from './LabelPageEditor.vue'
import type { LabelLayout } from './types'

defineProps<{ catalog: LabelCatalogSchema }>()
const model = defineModel<LabelLayout>({ required: true })
</script>
