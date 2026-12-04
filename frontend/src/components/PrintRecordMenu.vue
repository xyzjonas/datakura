<template>
  <q-btn-dropdown
    unelevated
    outline
    color="primary"
    label="Tisk"
    icon="sym_o_print"
    :loading="loading"
  >
    <q-list>
      <template v-for="doc in documents" :key="`${doc.target}-${doc.recordCode ?? recordCode}`">
        <q-item
          v-close-popup
          clickable
          data-test="print-pdf"
          @click="run(() => openRecordPdf(doc.target, codeOf(doc)))"
        >
          <q-item-section>
            <q-item-label>{{ doc.label }} - PDF</q-item-label>
          </q-item-section>
          <q-item-section side>
            <q-icon name="sym_o_picture_as_pdf" />
          </q-item-section>
        </q-item>
        <q-item
          v-close-popup
          clickable
          data-test="print-queue"
          @click="run(() => printRecord(doc.target, codeOf(doc)))"
        >
          <q-item-section>
            <q-item-label>{{ doc.label }} - tisk</q-item-label>
          </q-item-section>
          <q-item-section side>
            <q-icon name="sym_o_print" />
          </q-item-section>
        </q-item>
      </template>
    </q-list>
  </q-btn-dropdown>
</template>

<script setup lang="ts">
import type { DocumentTarget } from '@/client'
import { usePrint } from '@/composables/use-print'
import { ref } from 'vue'

type PrintDocument = {
  target: DocumentTarget
  label: string
  /** overrides `recordCode` (e.g. a linked warehouse order) */
  recordCode?: string
}

const props = defineProps<{
  recordCode?: string
  documents: PrintDocument[]
}>()

const { printRecord, openRecordPdf } = usePrint()
const loading = ref(false)

const codeOf = (doc: PrintDocument) => doc.recordCode ?? props.recordCode ?? ''

const run = async (action: () => Promise<unknown>) => {
  loading.value = true
  try {
    await action()
  } finally {
    loading.value = false
  }
}
</script>
