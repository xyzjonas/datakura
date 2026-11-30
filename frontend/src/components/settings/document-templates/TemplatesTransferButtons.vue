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
    :loading="importing"
    data-test="import-all"
    @click="fileInput?.click()"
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
} from '@/client'
import { useApi } from '@/composables/use-api'
import { useQuasar } from 'quasar'
import { ref } from 'vue'

const emit = defineEmits<{ (e: 'imported'): void }>()

const { onResponse } = useApi()
const $q = useQuasar()

const fileInput = ref<HTMLInputElement>()
const exporting = ref(false)
const importing = ref(false)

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
  } finally {
    exporting.value = false
  }
}

const importFile = async (file: File) => {
  importing.value = true
  try {
    const response = onResponse(
      await warehouseApiRoutesDocumentTemplatesImportDocumentTemplates({ body: { file } }),
    )
    if (!response) return
    $q.notify({ type: 'positive', message: 'Vzhledy dokladů byly naimportovány.' })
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
  if (!file) return
  $q.dialog({
    title: 'Importovat vzhledy dokladů',
    message: `Vzhledy dokladů z archivu „${file.name}“ přepíšou stávající vzhledy stejných dokladů. Neuložené změny v editoru se zahodí.`,
    cancel: true,
  }).onOk(() => void importFile(file))
}
</script>
