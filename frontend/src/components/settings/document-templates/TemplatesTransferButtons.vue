<template>
  <q-btn
    flat
    dense
    icon="sym_o_download"
    label="Export vše"
    title="Stáhnout všechny upravené vzhledy dokladů jako zip"
    :loading="exporting"
    data-test="export-all"
    @click="exportAll"
  />
  <q-btn
    flat
    dense
    icon="sym_o_upload"
    label="Import vše"
    title="Nahrát zip s vzhledy dokladů z jiné instance"
    :loading="checking"
    data-test="import-all"
    @click="fileInput?.click()"
  />
  <TemplatesImportDialog
    v-model="dialogOpen"
    :targets="pending?.targets ?? []"
    :file-name="pending?.file.name ?? ''"
    :loading="importing"
    @confirm="importPending"
  />
  <input
    ref="fileInput"
    type="file"
    accept=".zip,application/zip"
    class="hidden"
    data-test="import-file"
    @change="onFilePicked"
  />
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesDocumentTemplatesExportDocumentTemplates,
  warehouseApiRoutesDocumentTemplatesImportDocumentTemplates,
  warehouseApiRoutesDocumentTemplatesPreviewDocumentTemplatesImport,
  type DocumentTargetSchema,
} from '@/client'
import { useApi } from '@/composables/use-api'
import { useQuasar } from 'quasar'
import { ref } from 'vue'
import TemplatesImportDialog from './TemplatesImportDialog.vue'

const emit = defineEmits<{ (e: 'imported'): void }>()

const { onResponse } = useApi()
const $q = useQuasar()

const fileInput = ref<HTMLInputElement>()
const exporting = ref(false)
// validating the picked archive
const checking = ref(false)
const importing = ref(false)
const dialogOpen = ref(false)
// the validated archive waiting for the user's confirmation
const pending = ref<{ file: File; targets: DocumentTargetSchema[] }>()

const exportAll = async () => {
  exporting.value = true
  try {
    const response = await warehouseApiRoutesDocumentTemplatesExportDocumentTemplates()
    if (response.error) {
      onResponse(response)
      return
    }
    const blobUrl = URL.createObjectURL(response.data as unknown as Blob)
    const link = document.createElement('a')
    link.href = blobUrl
    link.download = 'document-templates.zip'
    link.click()
    URL.revokeObjectURL(blobUrl)
    $q.notify({ type: 'positive', message: 'Vzhledy dokladů byly exportovány.' })
  } finally {
    exporting.value = false
  }
}

const checkFile = async (file: File) => {
  checking.value = true
  try {
    const response = onResponse(
      await warehouseApiRoutesDocumentTemplatesPreviewDocumentTemplatesImport({ body: { file } }),
    )
    if (!response) return
    pending.value = { file, targets: response.data }
    dialogOpen.value = true
  } finally {
    checking.value = false
  }
}

const importPending = async () => {
  if (!pending.value) return
  importing.value = true
  try {
    const response = onResponse(
      await warehouseApiRoutesDocumentTemplatesImportDocumentTemplates({
        body: { file: pending.value.file },
      }),
    )
    if (!response) return
    const count = pending.value.targets.length
    dialogOpen.value = false
    pending.value = undefined
    $q.notify({
      type: 'positive',
      message: `Naimportováno vzhledů dokladů: ${count}.`,
    })
    emit('imported')
  } finally {
    importing.value = false
  }
}

const onFilePicked = (event: Event) => {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  // lets the same file be picked again
  input.value = ''
  if (file) void checkFile(file)
}
</script>
