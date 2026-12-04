<template>
  <div class="flex h-full flex-col gap-3">
    <p class="m-0 max-w-3xl text-sm text-muted">
      Libovolný počet štítků: každý má vlastní vzhled a lze mu přiřadit krok procesu, ve kterém se
      tiskne (a tiskárnu). Údaje se vybírají stejně jako na dokladech. Náhled je přesně to, co se
      vytiskne - změny se hned promítnou, uloží se až tlačítkem.
    </p>
    <div class="flex flex-wrap items-center gap-3">
      <q-select
        :model-value="labelId"
        :options="labels"
        option-value="id"
        option-label="name"
        emit-value
        map-options
        outlined
        label="Vyberte štítek"
        class="w-56"
        hide-bottom-space
        data-test="label"
        @update:model-value="selectLabel"
      />
      <q-btn
        flat
        dense
        icon="sym_o_add"
        label="Nový štítek"
        data-test="create"
        @click="createLabel"
        color="primary"
      />
      <q-space />
      <q-btn
        flat
        dense
        icon="sym_o_delete"
        label="Smazat"
        :disable="!template"
        data-test="delete"
        @click="confirmDelete"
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
        :color="isDirty ? 'primary' : 'positive'"
        :label="isDirty ? 'Uložit' : 'Uloženo'"
        :loading="saving"
        :disable="!isDirty"
        data-test="save"
        @click="save"
      />
    </div>
    <q-separator />
    <div v-if="template" class="flex flex-wrap gap-2">
      <q-input
        v-model="name"
        outlined
        dense
        label="Název"
        hint="Libovolné označení štítku"
        maxlength="100"
        hide-bottom-space
        data-test="name"
      />
      <q-select
        v-model="gate"
        :options="gateOptions"
        option-value="gate"
        option-label="label"
        clear-icon="sym_o_close_small"
        emit-value
        map-options
        clearable
        outlined
        dense
        label="Kdy se tiskne"
        hint="Pro kterou část objednávky je tento typ štítku určen"
        data-test="gate"
        class="flex-1"
      >
        <template #hint>Krok procesu, ve kterém se tento štítek tiskne</template>
      </q-select>
      <PrinterSelect
        v-model="printerCode"
        printer-type="zebra"
        label="Tiskárna"
        dense
        hint="Prázdné = výchozí tiskárna uživatele"
        data-test="printer"
      />
      <q-select
        v-model="recordCode"
        :options="recordOptions"
        option-value="code"
        option-label="label"
        emit-value
        map-options
        input-debounce="250"
        outlined
        dense
        :label="`${template.target_label} pro náhled`"
        class="w-72"
        hide-bottom-space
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
  warehouseApiRoutesLabelTemplatesCreateLabelTemplate,
  warehouseApiRoutesLabelTemplatesDeleteLabelTemplate,
  warehouseApiRoutesLabelTemplatesGetLabelGates,
  warehouseApiRoutesLabelTemplatesGetLabelItems,
  warehouseApiRoutesLabelTemplatesGetLabelRecords,
  warehouseApiRoutesLabelTemplatesGetLabelTargets,
  warehouseApiRoutesLabelTemplatesGetLabelTemplate,
  warehouseApiRoutesLabelTemplatesGetLabelTemplates,
  warehouseApiRoutesLabelTemplatesUpdateLabelTemplate,
  type DocumentRecordSchema,
  type LabelGate,
  type LabelGateSchema,
  type LabelItemSchema,
  type LabelTarget,
  type LabelTargetSchema,
  type LabelTemplateListItemSchema,
  type LabelTemplateSchema,
} from '@/client'
import PrinterSelect from '@/components/selects/PrinterSelect.vue'
import { useApi } from '@/composables/use-api'
import { useLabelPreview } from '@/composables/use-label-preview'
import { usePrint } from '@/composables/use-print'
import { useUnsavedChangesGuard } from '@/composables/use-unsaved-changes-guard'
import { useQuasar } from 'quasar'
import { computed, onMounted, ref } from 'vue'
import LabelCreateDialog from './label-templates/LabelCreateDialog.vue'
import LabelEditor from './label-templates/LabelEditor.vue'
import LabelPreview from './label-templates/LabelPreview.vue'
import type { LabelLayout } from './label-templates/types'

const { onResponse } = useApi()
const $q = useQuasar()
const { printTestLabel } = usePrint()

const labels = ref<LabelTemplateListItemSchema[]>([])
const targets = ref<LabelTargetSchema[]>([])
const gates = ref<LabelGateSchema[]>([])
const labelId = ref<number>()
const template = ref<LabelTemplateSchema>()
// the draft being edited
const name = ref('')
const gate = ref<LabelGate | null>(null)
const printerCode = ref<string | null>(null)
const layout = ref<LabelLayout>()
const target = ref<LabelTarget>()
const recordCode = ref<string>()
const recordOptions = ref<DocumentRecordSchema[]>([])
const itemIndex = ref<number>()
const itemOptions = ref<LabelItemSchema[]>([])
const saving = ref(false)
const testPrinting = ref(false)

// a label may only be used at the gates printing its document
const gateOptions = computed(() => gates.value.filter((g) => g.target === target.value))

const isDirty = computed(
  () =>
    !!template.value &&
    (JSON.stringify(layout.value) !== JSON.stringify(template.value.layout) ||
      name.value !== template.value.name ||
      (gate.value ?? null) !== template.value.gate ||
      (printerCode.value ?? null) !== template.value.printer_code),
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
  name.value = loaded.name
  gate.value = loaded.gate ?? null
  printerCode.value = loaded.printer_code ?? null
  layout.value = structuredClone(loaded.layout) as LabelLayout
}

const clear = () => {
  template.value = undefined
  labelId.value = undefined
  target.value = undefined
  layout.value = undefined
  recordCode.value = undefined
  recordOptions.value = []
  itemIndex.value = undefined
  itemOptions.value = []
}

const loadLabel = async (id: number) => {
  const response = onResponse(
    await warehouseApiRoutesLabelTemplatesGetLabelTemplate({ path: { label_id: id } }),
  )
  if (!response?.data) return
  const changedTarget = target.value !== response.data.target
  labelId.value = id
  target.value = response.data.target
  applyTemplate(response.data)
  // the preview record only changes with the kind of document
  if (changedTarget || !recordCode.value) {
    recordCode.value = undefined
    itemIndex.value = undefined
    itemOptions.value = []
    await loadRecords()
    recordCode.value = recordOptions.value[0]?.code
    await loadItems(recordCode.value)
  }
}

const confirmDiscard = (action: () => void) => {
  if (!isDirty.value) {
    action()
    return
  }
  $q.dialog({
    title: 'Neuložené změny',
    message: 'Štítek obsahuje neuložené změny. Opravdu je zahodit?',
    cancel: true,
  }).onOk(action)
}

const selectLabel = (id: number) => confirmDiscard(() => void loadLabel(id))

const refresh = async () => {
  const [labelList, gateList] = await Promise.all([
    warehouseApiRoutesLabelTemplatesGetLabelTemplates(),
    warehouseApiRoutesLabelTemplatesGetLabelGates(),
  ])
  labels.value = onResponse(labelList)?.data ?? labels.value
  gates.value = onResponse(gateList)?.data ?? gates.value
}

onMounted(async () => {
  const response = onResponse(await warehouseApiRoutesLabelTemplatesGetLabelTargets())
  targets.value = response?.data ?? []
  await refresh()
  const first = labels.value[0]
  if (first) await loadLabel(first.id)
})

const createLabel = () =>
  confirmDiscard(() => {
    $q.dialog({ component: LabelCreateDialog, componentProps: { targets: targets.value } }).onOk(
      async (body: { name: string; target: LabelTarget }) => {
        const response = onResponse(
          await warehouseApiRoutesLabelTemplatesCreateLabelTemplate({ body }),
        )
        if (!response?.data) return
        await refresh()
        await loadLabel(response.data.id)
        $q.notify({ type: 'positive', message: 'Štítek byl vytvořen.' })
      },
    )
  })

const save = async () => {
  if (!labelId.value || !layout.value) return
  saving.value = true
  try {
    const response = onResponse(
      await warehouseApiRoutesLabelTemplatesUpdateLabelTemplate({
        path: { label_id: labelId.value },
        body: {
          name: name.value,
          gate: gate.value,
          printer_code: printerCode.value,
          layout: layout.value,
        },
      }),
    )
    if (response?.data) {
      applyTemplate(response.data)
      await refresh()
      $q.notify({ type: 'positive', message: 'Štítek byl uložen.' })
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

const remove = async () => {
  if (!labelId.value) return
  const response = onResponse(
    await warehouseApiRoutesLabelTemplatesDeleteLabelTemplate({
      path: { label_id: labelId.value },
    }),
  )
  if (!response) return
  clear()
  await refresh()
  const first = labels.value[0]
  if (first) await loadLabel(first.id)
  $q.notify({ type: 'positive', message: 'Štítek byl smazán.' })
}

const confirmDelete = () =>
  $q
    .dialog({
      title: 'Smazat štítek',
      message: template.value?.gate
        ? 'Štítek se přestane tisknout, v jeho kroku procesu se použije výchozí vzhled.'
        : 'Štítek bude nenávratně smazán.',
      cancel: true,
    })
    .onOk(() => void remove())
</script>
