<template>
  <q-dialog v-model="open" :persistent="running">
    <q-card class="w-full max-w-2xl">
      <q-card-section class="flex items-center gap-3">
        <h2 class="text-lg font-semibold uppercase">Import produktů z Excelu</h2>
        <q-space />
        <q-btn v-close-popup flat round dense icon="sym_o_close" :disable="running" />
      </q-card-section>

      <q-card-section class="flex flex-col gap-3">
        <p class="text-sm text-muted">
          Nahrajte soubor .xlsx exportovaný z tohoto přehledu. Produkty se párují podle kódu,
          existující se upraví, neznámé se vytvoří. Nic se nemaže.
        </p>
        <q-file
          v-model="file"
          dense
          outlined
          accept=".xlsx"
          label="Soubor .xlsx"
          :disable="running"
          data-test="file"
        />

        <template v-if="status">
          <q-linear-progress
            :value="status.state === 'pending' ? undefined : (status.percent ?? 0) / 100"
            :indeterminate="status.state === 'pending'"
            rounded
            size="10px"
            data-test="progress"
          />
          <div v-if="status.state === 'running'" class="text-sm" data-test="progress-label">
            <strong>{{ status.percent ?? 0 }} %</strong>
            <span class="text-muted ml-2">
              {{ status.stage_done }} / {{ status.stage_total }} řádků
            </span>
          </div>
          <q-banner
            v-else-if="status.state === 'failed'"
            rounded
            class="bg-negative/15"
            data-test="error"
          >
            {{ status.error }}
          </q-banner>
          <ProductImportResult v-else-if="status.result" :result="status.result" />
        </template>
      </q-card-section>

      <q-card-actions align="right">
        <q-btn v-close-popup flat label="Zavřít" :disable="running" />
        <q-btn
          unelevated
          color="primary"
          label="Importovat"
          :disable="!file || status?.state === 'succeeded'"
          :loading="running"
          data-test="start"
          @click="startImport"
        />
      </q-card-actions>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import ProductImportResult from '@/components/product/ProductImportResult.vue'
import { useProductImportJob } from '@/composables/use-product-import-job'
import { ref, watch } from 'vue'

const open = defineModel<boolean>({ required: true })
const emit = defineEmits<{ imported: [] }>()

const file = ref<File | null>(null)
const { status, running, start, reset } = useProductImportJob()

const startImport = async () => {
  if (file.value) {
    await start(file.value)
  }
}

watch(open, (isOpen) => {
  if (!isOpen) {
    file.value = null
    reset()
  }
})

// the list behind the dialog needs a refresh once the products have changed
watch(
  () => status.value?.state,
  (state) => {
    if (state === 'succeeded') {
      emit('imported')
    }
  },
)
</script>
