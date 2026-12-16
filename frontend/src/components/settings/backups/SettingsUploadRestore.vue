<template>
  <div>
    <q-file
      v-model="file"
      outlined
      dense
      hide-bottom-space
      class="w-72"
      label="Obnovit z nahraného souboru"
      accept=".json,application/json"
      :loading="previewing"
      data-test="backup-file"
      @update:model-value="preview"
    />

    <q-dialog v-model="dialog" persistent>
      <q-card class="w-full max-w-xl">
        <div class="p-4 flex flex-col gap-3">
          <h2 class="text-lg font-semibold">Náhled obnovy nastavení</h2>
          <SettingsRestoreSummary v-if="summary" :summary="summary" />
          <div class="flex justify-end gap-2">
            <q-btn
              flat
              label="Zrušit"
              :disable="importing"
              data-test="backup-cancel"
              @click="close"
            />
            <q-btn
              color="primary"
              label="Obnovit nastavení"
              :loading="importing"
              data-test="backup-confirm"
              @click="confirm"
            />
          </div>
        </div>
      </q-card>
    </q-dialog>
  </div>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesSettingsBackupImportSettings,
  warehouseApiRoutesSettingsBackupPreviewSettingsImport,
} from '@/client/sdk.gen'
import type { SettingsBackupSummarySchema } from '@/client'
import { useApi } from '@/composables/use-api'
import { useQuasar } from 'quasar'
import { ref } from 'vue'
import SettingsRestoreSummary from './SettingsRestoreSummary.vue'

const emit = defineEmits<{ imported: [] }>()

const { onResponse } = useApi()
const $q = useQuasar()

const file = ref<File | null>(null)
const dialog = ref(false)
const summary = ref<SettingsBackupSummarySchema>()
const previewing = ref(false)
const importing = ref(false)

const preview = async (picked: File | null) => {
  if (!picked) return
  previewing.value = true
  try {
    const response = onResponse(
      await warehouseApiRoutesSettingsBackupPreviewSettingsImport({ body: { file: picked } }),
    )
    if (response?.data) {
      summary.value = response.data
      dialog.value = true
    } else {
      file.value = null
    }
  } finally {
    previewing.value = false
  }
}

const close = () => {
  dialog.value = false
  file.value = null
}

const confirm = async () => {
  if (!file.value) return
  importing.value = true
  try {
    const response = onResponse(
      await warehouseApiRoutesSettingsBackupImportSettings({ body: { file: file.value } }),
    )
    if (response?.data) {
      $q.notify({ type: 'positive', message: 'Nastavení obnoveno' })
      close()
      emit('imported')
    }
  } finally {
    importing.value = false
  }
}
</script>
