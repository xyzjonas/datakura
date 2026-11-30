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
      <q-item
        v-for="doc in documents"
        :key="doc.target"
        v-close-popup
        clickable
        @click="print(doc.target)"
      >
        <q-item-section>
          <q-item-label>{{ doc.label }}</q-item-label>
        </q-item-section>
        <q-item-section side>
          <q-icon name="sym_o_print" />
        </q-item-section>
      </q-item>
    </q-list>
  </q-btn-dropdown>
</template>

<script setup lang="ts">
import type { DocumentTarget } from '@/client'
import { usePrint } from '@/composables/use-print'
import { ref } from 'vue'

const props = defineProps<{
  recordCode: string
  documents: { target: DocumentTarget; label: string }[]
}>()

const { printRecord } = usePrint()
const loading = ref(false)

const print = async (target: DocumentTarget) => {
  loading.value = true
  try {
    await printRecord(target, props.recordCode)
  } finally {
    loading.value = false
  }
}
</script>
