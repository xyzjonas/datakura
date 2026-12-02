<template>
  <div class="flex h-full flex-col gap-3">
    <p class="m-0 max-w-3xl text-sm text-muted">
      Vzhled tištěných štítků: čárový kód a nad ním a pod ním jeden řádek textu. Údaje se vybírají
      stejně jako na dokladech. Náhled je přesně to, co se vytiskne - změny se hned promítnou, uloží
      se až tlačítkem.
    </p>
    <div class="flex flex-wrap items-center gap-3">
      <q-select
        :model-value="target"
        :options="targets"
        option-value="target"
        option-label="label"
        emit-value
        map-options
        outlined
        dense
        label="Štítek"
        class="w-48"
        hide-bottom-space
        data-test="target"
        @update:model-value="selectTarget"
      />
      <q-select
        v-model="recordCode"
        :options="recordOptions"
        option-value="code"
        option-label="label"
        emit-value
        map-options
        use-input
        input-debounce="250"
        outlined
        dense
        :label="`${template?.label ?? 'Doklad'} pro náhled`"
        class="w-72"
        hide-bottom-space
        :disable="!target"
        data-test="record"
        @filter="filterRecords"
        @update:model-value="loadItems"
      >
        <template #no-option>
          <q-item><q-item-section class="text-muted">Žádný záznam</q-item-section></q-item>
        </template>
      </q-select>
      <q-select
        v-model="itemIndex"
        :options="itemOptions"
        option-value="index"
        option-label="label"
        emit-value
        map-options
        outlined
        dense
        label="Položka pro náhled"
        class="w-80"
        hide-bottom-space
        :disable="!itemOptions.length"
        data-test="item"
      />
      <q-space />
      <q-badge v-if="template" :color="template.is_default ? 'grey' : 'primary'">
        {{ template.is_default ? 'výchozí vzhled' : 'upravený vzhled' }}
      </q-badge>
      <q-btn
        flat
        dense
        icon="sym_o_restart_alt"
        label="Výchozí"
        :disable="!template || template.is_default"
        data-test="reset"
        @click="confirmReset"
      />
      <q-btn
        flat
        dense
        icon="sym_o_print"
        label="Zkušební tisk"
        :loading="testPrinting"
        :disable="!canTestPrint"
        data-test="test-print"
        @click="testPrint"
      >
        <q-tooltip>Vytiskne právě zobrazený náhled (i neuložený) na štítkovou tiskárnu</q-tooltip>
      </q-btn>
      <q-btn
        unelevated
        color="primary"
        label="uložit"
        :loading="saving"
        :disable="!isDirty"
        data-test="save"
        @click="save"
      />
    </div>
    <div v-if="template && layout" class="grid h-[75vh] grid-cols-[minmax(20rem,26rem)_1fr] gap-3">
      <div class="overflow-y-auto pr-1">
        <LabelEditor v-model="layout" :catalog="template.catalog" />
      </div>
      <LabelPreview
        :preview="preview"
        :dpi="layout.page.dpi"
        :loading="previewLoading"
        :failed="failed"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesLabelTemplatesGetLabelItems,
  warehouseApiRoutesLabelTemplatesGetLabelRecords,
  warehouseApiRoutesLabelTemplatesGetLabelTargets,
  warehouseApiRoutesLabelTemplatesGetLabelTemplate,
  warehouseApiRoutesLabelTemplatesResetLabelTemplate,
  warehouseApiRoutesLabelTemplatesUpdateLabelTemplate,
  type DocumentRecordSchema,
  type LabelItemSchema,
  type LabelTarget,
  type LabelTargetSchema,
  type LabelTemplateSchema,
} from '@/client'
import { useApi } from '@/composables/use-api'
import { useLabelPreview } from '@/composables/use-label-preview'
import { usePrint } from '@/composables/use-print'
import { useUnsavedChangesGuard } from '@/composables/use-unsaved-changes-guard'
import { useQuasar } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import LabelEditor from './label-templates/LabelEditor.vue'
import LabelPreview from './label-templates/LabelPreview.vue'
import type { LabelLayout } from './label-templates/types'

const { onResponse } = useApi()
const $q = useQuasar()
const { printTestLabel } = usePrint()

const targets = ref<LabelTargetSchema[]>([])
const target = ref<LabelTarget>()
const template = ref<LabelTemplateSchema>()
// the draft being edited
const layout = ref<LabelLayout>()
const recordCode = ref<string>()
const recordOptions = ref<DocumentRecordSchema[]>([])
const itemIndex = ref<number>()
const itemOptions = ref<LabelItemSchema[]>([])
const saving = ref(false)
const testPrinting = ref(false)

const isDirty = computed(
  () => !!template.value && JSON.stringify(layout.value) !== JSON.stringify(template.value.layout),
)

useUnsavedChangesGuard(isDirty)

const {
  preview,
  failed,
  loading: previewLoading,
} = useLabelPreview(target, recordCode, itemIndex, layout)

const loadRecords = async (query?: string) => {
  if (!target.value) return
  const response = onResponse(
    await warehouseApiRoutesLabelTemplatesGetLabelRecords({
      path: { target: target.value },
      query: { q: query || undefined },
    }),
  )
  recordOptions.value = response?.data ?? []
}

const filterRecords = (query: string, update: (fn: () => void) => void) => {
  void loadRecords(query).then(() => update(() => {}))
}

// the items of the picked document feed the preview, the first one is picked
const loadItems = async (code?: string) => {
  itemIndex.value = undefined
  itemOptions.value = []
  if (!target.value || !code) return
  const response = onResponse(
    await warehouseApiRoutesLabelTemplatesGetLabelItems({
      path: { target: target.value, record_code: code },
    }),
  )
  itemOptions.value = response?.data ?? []
  itemIndex.value = itemOptions.value[0]?.index
}

const applyTemplate = (loaded: LabelTemplateSchema) => {
  template.value = loaded
  layout.value = structuredClone(loaded.layout) as LabelLayout
}

const loadTarget = async (value: LabelTarget) => {
  const response = onResponse(
    await warehouseApiRoutesLabelTemplatesGetLabelTemplate({ path: { target: value } }),
  )
  if (!response?.data) return
  target.value = value
  recordCode.value = undefined
  itemIndex.value = undefined
  itemOptions.value = []
  applyTemplate(response.data)
  await loadRecords()
  recordCode.value = recordOptions.value[0]?.code
  await loadItems(recordCode.value)
}

const selectTarget = (value: LabelTarget) => {
  if (!isDirty.value) {
    void loadTarget(value)
    return
  }
  $q.dialog({
    title: 'Neuložené změny',
    message: 'Vzhled štítku obsahuje neuložené změny. Opravdu je zahodit?',
    cancel: true,
  }).onOk(() => void loadTarget(value))
}

const refreshTargets = async () => {
  const response = onResponse(await warehouseApiRoutesLabelTemplatesGetLabelTargets())
  targets.value = response?.data ?? targets.value
}

onMounted(async () => {
  await refreshTargets()
  const first = targets.value[0]
  if (first) await loadTarget(first.target)
})

const save = async () => {
  if (!target.value || !layout.value) return
  saving.value = true
  try {
    const response = onResponse(
      await warehouseApiRoutesLabelTemplatesUpdateLabelTemplate({
        path: { target: target.value },
        body: { layout: layout.value },
      }),
    )
    if (response?.data) {
      applyTemplate(response.data)
      await refreshTargets()
      $q.notify({ type: 'positive', message: 'Vzhled štítku byl uložen.' })
    }
  } finally {
    saving.value = false
  }
}

const canTestPrint = computed(
  () => !!target.value && !!recordCode.value && itemIndex.value !== undefined && !!layout.value,
)

const testPrint = async () => {
  if (!target.value || !recordCode.value || itemIndex.value === undefined || !layout.value) return
  testPrinting.value = true
  try {
    await printTestLabel(target.value, recordCode.value, itemIndex.value, layout.value)
  } finally {
    testPrinting.value = false
  }
}

const reset = async () => {
  if (!target.value) return
  const response = onResponse(
    await warehouseApiRoutesLabelTemplatesResetLabelTemplate({ path: { target: target.value } }),
  )
  if (response?.data) {
    applyTemplate(response.data)
    await refreshTargets()
    $q.notify({ type: 'positive', message: 'Obnoven výchozí vzhled.' })
  }
}

const confirmReset = () =>
  $q
    .dialog({
      title: 'Obnovit výchozí vzhled',
      message: 'Vlastní úpravy vzhledu štítku budou nenávratně smazány.',
      cancel: true,
    })
    .onOk(() => void reset())
</script>
