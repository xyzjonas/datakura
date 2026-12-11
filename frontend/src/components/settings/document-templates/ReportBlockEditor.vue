<template>
  <LayoutBlock title="Protokol – položky">
    <p class="m-0 text-xs text-muted">
      Pro každou položku výrobního požadavku se vytiskne blok atributů a pod ním tabulka měření tak,
      jak byla zadána.
    </p>
    <SectionFieldsEditor v-model="model" :options="options" />
  </LayoutBlock>
</template>

<script setup lang="ts">
import type { CatalogFieldSchema, ReportBlockSchema } from '@/client'
import LayoutBlock from './LayoutBlock.vue'
import SectionFieldsEditor from './SectionFieldsEditor.vue'

defineProps<{ options: CatalogFieldSchema[] }>()
const model = defineModel<Required<ReportBlockSchema>>({ required: true })
</script>
