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
          label="Zobrazit kód v nadpisu"
        />
      </div>
      <div class="flex items-center gap-2">
        <q-toggle v-model="model.header.logo_top_right" dense data-test="header-logo-top-right" />
        <div class="text-sm">Logo v řádku s nadpisem</div>
      </div>
      <div v-if="model.header.logo_top_right" class="flex items-center gap-2">
        <q-toggle v-model="model.header.logo_left" dense data-test="header-logo-left" />
        <div class="text-sm">Logo vlevo, nadpis vpravo</div>
      </div>
      <div class="flex items-center gap-2">
        <q-toggle v-model="model.header.title_border" dense data-test="header-title-border" />
        <div class="text-sm">Čára pod řádkem s nadpisem</div>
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
      <SectionFieldsEditor v-model="model.header" :options="catalog.header_fields" />
      <div class="flex flex-col gap-1" data-test="page-header">
        <div class="text-sm font-semibold">Záhlaví od 2. strany</div>
        <FieldListEditor v-model="model.header.page_header" :options="catalog.header_fields" />
        <p class="m-0 text-xs text-muted">
          Tiskne se jen do PDF, do horního okraje stránky – potřebuje horní okraj alespoň 30 px.
        </p>
      </div>
    </LayoutBlock>

    <PartyBlockEditor
      v-if="!isManufacturing"
      v-model="model.supplier"
      heading="Dodavatel"
      :options="catalog.supplier_fields"
    />
    <PartyBlockEditor
      v-model="model.customer"
      :heading="isManufacturing ? 'Zákazník (ze zákaznické objednávky)' : 'Odběratel'"
      :options="catalog.customer_fields"
    />

    <WhenWhereEditor v-if="isManufacturing" v-model="model.when_where" />
    <TextBlockEditor
      v-if="isConformity"
      v-model="model.text_top"
      title="Text před podpisem"
      test-prefix="text-top"
      :placeholders="catalog.text_placeholders ?? []"
    />
    <ReportBlockEditor
      v-if="isReport"
      v-model="model.report"
      :options="catalog.report_fields ?? []"
    />
    <SignatureEditor
      v-if="isManufacturing"
      v-model="model.signature"
      v-model:image="model.page.signature"
    />
    <TextBlockEditor
      v-if="isConformity"
      v-model="model.text_bottom"
      title="Text za podpisem"
      test-prefix="text-bottom"
      :placeholders="catalog.text_placeholders ?? []"
    />

    <LayoutBlock
      v-if="!isManufacturing"
      v-model:enabled="model.items.enabled"
      title="Tabulka položek"
      toggleable
    >
      <div class="text-sm font-semibold">Sloupce</div>
      <FieldListEditor v-model="model.items.columns" :options="catalog.item_columns" />
      <div class="text-sm font-semibold">Souhrny pod tabulkou</div>
      <FieldListEditor v-model="model.items.summaries" :options="catalog.summaries" row-style />
      <q-toggle
        v-if="catalog.has_tax_summary"
        v-model="model.items.tax_summary"
        dense
        label="Souhrnná tabulka DPH (podle sazeb)"
        data-test="items-tax-summary"
      />
      <OrderHeaderEditor
        v-if="hasOrderHeader"
        v-model="model.items.order_header"
        :options="catalog.order_header_fields ?? []"
      />
    </LayoutBlock>

    <LayoutBlock
      v-if="catalog.has_ship_to"
      v-model:enabled="model.ship_to.enabled"
      title="Adresa doručení a kontakt"
      toggleable
      data-test="ship-to-block"
    >
      <p class="m-0 text-xs text-muted">
        Adresa doručení a kontakt ze zásilky se vytiskne nad patičkou (jen když jsou vyplněné).
      </p>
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
import ReportBlockEditor from './ReportBlockEditor.vue'
import SectionFieldsEditor from './SectionFieldsEditor.vue'
import SignatureEditor from './SignatureEditor.vue'
import TextBlockEditor from './TextBlockEditor.vue'
import WhenWhereEditor from './WhenWhereEditor.vue'
import type { DocumentLayout } from './types'

const props = defineProps<{ catalog: DocumentCatalogSchema }>()
const emit = defineEmits<{ (e: 'apply-page-to-all'): void }>()
const model = defineModel<DocumentLayout>({ required: true })

// only the invoice offers the per-order header (and with it the second title)
const hasOrderHeader = computed(() => !!props.catalog.order_header_fields?.length)

// the manufacturing report: customer only, a section per item and a signature
const isReport = computed(() => !!props.catalog.report_fields?.length)
// the declaration of conformity: the same, but two rich texts instead of the item sections
const isConformity = computed(() => !!props.catalog.text_placeholders?.length)
const isManufacturing = computed(() => isReport.value || isConformity.value)

const positions = [
  { value: 'top-left', label: 'Nahoře vlevo' },
  { value: 'top-center', label: 'Nahoře uprostřed' },
  { value: 'top-right', label: 'Nahoře vpravo' },
  { value: 'bottom-left', label: 'Dole vlevo' },
  { value: 'bottom-center', label: 'Dole uprostřed' },
  { value: 'bottom-right', label: 'Dole vpravo' },
]
</script>
