<template>
  <DocumentMenuItem
    icon="sym_o_download"
    label="Export do ABRA Flexi (XML)"
    data-test="accounting-export"
    @click="download"
  />
</template>

<script setup lang="ts">
import DocumentMenuItem from '@/components/document/DocumentMenuItem.vue'
import { useQuasar } from 'quasar'

const props = defineProps<{
  /** Calls the export endpoint (must request the body as a blob). */
  fetchExport: () => Promise<{ data?: unknown; error?: unknown }>
  filename: string
}>()

const $q = useQuasar()

const download = async () => {
  const response = await props.fetchExport()
  if (response.error || !response.data) {
    $q.notify({ type: 'negative', message: 'Export se nepodařilo vytvořit.' })
    return
  }
  const blobUrl = URL.createObjectURL(response.data as Blob)
  const link = document.createElement('a')
  link.href = blobUrl
  link.download = props.filename
  link.click()
  setTimeout(() => URL.revokeObjectURL(blobUrl), 100)
}
</script>
