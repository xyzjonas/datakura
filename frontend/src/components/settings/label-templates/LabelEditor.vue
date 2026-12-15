<template>
  <div class="flex flex-col gap-2">
    <LayoutBlock v-for="(section, index) in model.sections" :key="index" :title="title(index)">
      <ListRow
        :index="index"
        :count="model.sections.length"
        data-test="label-section-row"
        @move="move(index, $event)"
        @remove="remove(index)"
      >
        <LabelSectionRow v-model="model.sections[index]!" :options="catalog.fields" />
      </ListRow>
    </LayoutBlock>
    <p v-if="!model.sections.length" class="m-0 text-sm text-muted">Štítek je prázdný.</p>
    <p v-if="full" class="m-0 text-xs text-muted">Více sekcí už přidat nelze.</p>
    <q-btn
      v-else
      flat
      dense
      icon="sym_o_add"
      label="Přidat sekci"
      data-test="add-section"
      @click="add"
    />
    <LabelPageEditor v-model="model.page" />
  </div>
</template>

<script setup lang="ts">
import type { LabelCatalogSchema } from '@/client'
import { computed } from 'vue'
import LayoutBlock from '../document-templates/LayoutBlock.vue'
import ListRow from '../document-templates/ListRow.vue'
import LabelSectionRow from './LabelSectionRow.vue'
import LabelPageEditor from './LabelPageEditor.vue'
import type { LabelLayout } from './types'

// keep in sync with MAX_SECTIONS of the API
const MAX_SECTIONS = 10

defineProps<{ catalog: LabelCatalogSchema }>()
const model = defineModel<LabelLayout>({ required: true })

const full = computed(() => model.value.sections.length >= MAX_SECTIONS)

const title = (index: number) => `Sekce ${index + 1}`
const add = () => {
  model.value.sections.push({ columns: [[]], align: 'center' })
}
const remove = (index: number) => {
  model.value.sections.splice(index, 1)
}
const move = (index: number, by: -1 | 1) => {
  const [moved] = model.value.sections.splice(index, 1)
  model.value.sections.splice(index + by, 0, moved!)
}
</script>
