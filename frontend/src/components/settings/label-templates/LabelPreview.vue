<template>
  <div
    class="relative flex h-full min-h-60 flex-col gap-3 overflow-auto rounded-md border border-solid border-gray-300 bg-gray-100 p-4"
  >
    <q-inner-loading :showing="loading" />
    <p v-if="failed" class="m-0 text-sm text-negative">Náhled se nepodařilo načíst.</p>
    <p v-else-if="!preview && !loading" class="m-0 text-sm text-muted">
      Vyberte doklad a položku, ze které se má štítek vykreslit.
    </p>
    <template v-if="preview">
      <!-- the true size of the label on the screen: 1 printer dot = 96 / dpi CSS px -->
      <div class="w-fit shadow-md">
        <img
          :src="src"
          :width="cssPx(preview.width_dots)"
          :height="cssPx(preview.height_dots)"
          alt="Náhled štítku"
          class="block bg-white"
          data-test="label-image"
        />
      </div>
      <p class="m-0 text-xs text-muted">
        {{ preview.width_dots }} × {{ preview.height_dots }} bodů ({{ dpi }} dpi), zobrazeno ve
        skutečné velikosti.
      </p>
      <q-banner
        v-if="preview.warnings.length"
        dense
        rounded
        class="bg-orange-1 text-orange-9"
        data-test="warnings"
      >
        <div v-for="w in preview.warnings" :key="w">{{ w }}</div>
      </q-banner>
      <q-expansion-item dense label="ZPL" header-class="text-sm text-muted">
        <pre class="m-0 overflow-auto rounded bg-white p-2 text-xs" data-test="zpl">{{
          preview.zpl
        }}</pre>
      </q-expansion-item>
    </template>
  </div>
</template>

<script setup lang="ts">
import type { LabelPreviewSchema } from '@/client'
import { computed } from 'vue'

const props = defineProps<{
  preview?: LabelPreviewSchema
  dpi: number
  loading?: boolean
  failed?: boolean
}>()

const CSS_DPI = 96
const cssPx = (dots: number) => (dots * CSS_DPI) / props.dpi

// an <img> never runs scripts, whatever the SVG carries
const src = computed(() =>
  props.preview ? `data:image/svg+xml;charset=utf-8,${encodeURIComponent(props.preview.svg)}` : '',
)
</script>
