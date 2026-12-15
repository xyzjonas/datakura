<template>
  <div class="flex flex-col gap-2" data-test="label-section">
    <div class="flex flex-wrap items-center gap-2">
      <q-btn-toggle
        :model-value="model.columns.length"
        :options="columnOptions"
        unelevated
        dense
        toggle-color="primary"
        color="grey-3"
        text-color="dark"
        data-test="columns"
        @update:model-value="setColumns"
      />
      <q-btn-toggle
        v-model="model.align"
        :options="alignOptions"
        unelevated
        dense
        toggle-color="primary"
        color="grey-3"
        text-color="dark"
        data-test="align"
      />
    </div>
    <template v-if="model.columns.length === 2">
      <div v-for="(label, side) in ['Levý sloupec', 'Pravý sloupec']" :key="side">
        <p class="m-0 mb-1 text-xs font-medium text-muted">{{ label }}</p>
        <LabelSectionEditor
          v-model="model.columns[side]!"
          :options="options"
          :data-test="side ? 'right-column' : 'left-column'"
        />
      </div>
    </template>
    <LabelSectionEditor v-else v-model="model.columns[0]!" :options="options" barcode />
  </div>
</template>

<script setup lang="ts">
import type { CatalogFieldSchema } from '@/client'
import LabelSectionEditor from './LabelSectionEditor.vue'
import type { LabelSection } from './types'

defineProps<{ options: CatalogFieldSchema[] }>()
const model = defineModel<LabelSection>({ required: true })

const columnOptions = [
  { label: '1 sloupec', value: 1 },
  { label: '2 sloupce', value: 2 },
]
const alignOptions = [
  { label: 'Vlevo', value: 'left' },
  { label: 'Na střed', value: 'center' },
  { label: 'Vpravo', value: 'right' },
  { label: 'Roztáhnout', value: 'between' },
]

// the second column starts empty; dropping it drops its lines (barcode lines need a single column)
const setColumns = (count: number) => {
  if (count === model.value.columns.length) return
  model.value.columns =
    count === 2 ? [model.value.columns[0] ?? [], []] : [model.value.columns[0] ?? []]
}
</script>
