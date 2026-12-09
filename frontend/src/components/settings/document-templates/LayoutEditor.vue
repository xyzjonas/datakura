<template>
  <div class="flex flex-col gap-2">
    <LayoutBlock title="Hlavička">
      <q-input
        v-model="model.header.title"
        outlined
        dense
        hide-bottom-space
        label="Nadpis dokladu"
        maxlength="100"
        data-test="header-title"
      />
      <div class="flex items-center gap-2">
        <q-toggle
          v-model="model.header.show_code_in_title"
          dense
          data-test="header-code-in-title"
        />
        <div class="text-sm">Kód dokladu v nadpisu (např. „Objednávka OP123456“)</div>
      </div>
      <div class="flex items-center gap-2">
        <q-toggle v-model="model.header.logo_top_right" dense data-test="header-logo-top-right" />
        <div class="text-sm">Logo vpravo nahoře (v řádku s nadpisem)</div>
      </div>
      <q-input
        v-if="hasOrderHeader"
        v-model="model.header.title_multi"
        outlined
        dense
        hide-bottom-space
        label="Nadpis pro více objednávek"
        hint="Použije se, když doklad obsahuje položky z 2 a více objednávek"
        maxlength="100"
        data-test="header-title-multi"
      />
      <div v-for="section in sections" :key="section.key" class="flex flex-col gap-1">
        <div class="text-sm font-semibold">{{ section.label }}</div>
        <FieldListEditor
          v-model="model.header[section.key]"
          :options="catalog.header_fields"
          row-style
        />
      </div>
      <div class="flex flex-col gap-1" data-test="page-header">
        <div class="text-sm font-semibold">Záhlaví od 2. strany</div>
        <FieldListEditor v-model="model.header.page_header" :options="catalog.header_fields" />
        <p class="m-0 text-xs text-muted">
          Tiskne se jen do PDF, do horního okraje stránky – potřebuje horní okraj alespoň 30 px.
        </p>
      </div>
    </LayoutBlock>

    <PartyBlockEditor
      v-model="model.supplier"
      heading="Dodavatel"
      :options="catalog.supplier_fields"
    />
    <PartyBlockEditor
      v-model="model.customer"
      heading="Odběratel"
      :options="catalog.customer_fields"
    />

    <LayoutBlock v-model:enabled="model.items.enabled" title="Tabulka položek" toggleable>
      <div class="text-sm font-semibold">Sloupce</div>
      <FieldListEditor v-model="model.items.columns" :options="catalog.item_columns" />
      <div class="text-sm font-semibold">Souhrny pod tabulkou</div>
      <FieldListEditor v-model="model.items.summaries" :options="catalog.summaries" row-style />
      <OrderHeaderEditor
        v-if="hasOrderHeader"
        v-model="model.items.order_header"
        :options="catalog.order_header_fields ?? []"
      />
    </LayoutBlock>

    <LayoutBlock v-model:enabled="model.footer.enabled" title="Patička" toggleable>
      <FooterTextEditor v-model="model.footer.text" />
    </LayoutBlock>

    <PageBlockEditor
      v-model="model.page"
      :fonts="catalog.fonts"
      @apply-to-all="emit('apply-page-to-all')"
    />

    <LayoutBlock v-model:enabled="model.pagination.enabled" title="Číslování stran" toggleable>
      <q-select
        v-model="model.pagination.position"
        :options="positions"
        emit-value
        map-options
        outlined
        dense
        hide-bottom-space
        label="Umístění čísla strany"
        data-test="pagination-position"
      />
      <p class="m-0 text-xs text-muted">Číslo strany se tiskne jen do PDF, náhled nestránkuje.</p>
    </LayoutBlock>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { DocumentCatalogSchema } from '@/client'
import FieldListEditor from './FieldListEditor.vue'
import FooterTextEditor from './FooterTextEditor.vue'
import LayoutBlock from './LayoutBlock.vue'
import OrderHeaderEditor from './OrderHeaderEditor.vue'
import PageBlockEditor from './PageBlockEditor.vue'
import PartyBlockEditor from './PartyBlockEditor.vue'
import type { DocumentLayout } from './types'

const props = defineProps<{ catalog: DocumentCatalogSchema }>()
const emit = defineEmits<{ (e: 'apply-page-to-all'): void }>()
const model = defineModel<DocumentLayout>({ required: true })

// only the invoice offers the per-order header (and with it the second title)
const hasOrderHeader = computed(() => !!props.catalog.order_header_fields?.length)

const sections = [
  { key: 'left', label: 'Vlevo' },
  { key: 'middle', label: 'Uprostřed' },
  { key: 'right', label: 'Vpravo' },
] as const

const positions = [
  { value: 'top-left', label: 'Nahoře vlevo' },
  { value: 'top-center', label: 'Nahoře uprostřed' },
  { value: 'top-right', label: 'Nahoře vpravo' },
  { value: 'bottom-left', label: 'Dole vlevo' },
  { value: 'bottom-center', label: 'Dole uprostřed' },
  { value: 'bottom-right', label: 'Dole vpravo' },
]
</script>
