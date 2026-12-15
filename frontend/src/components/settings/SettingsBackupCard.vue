<template>
  <q-card flat bordered class="rounded-md">
    <div class="p-4 flex flex-col gap-3">
      <p class="text-sm text-muted max-w-3xl">
        Záloha uloží veškeré nastavení aplikace (kromě uživatelů, účtu a importu dat) do jednoho
        souboru. Nahrání souboru nastavení doplní a aktualizuje podle názvů a kódů, nic nemaže.
        Heslo k SMTP serveru se nezálohuje, po obnovení je nutné ho zadat znovu.
      </p>
      <div class="flex items-center gap-3 flex-wrap">
        <q-btn
          outline
          color="primary"
          icon="sym_o_download"
          label="Stáhnout zálohu"
          :loading="exporting"
          data-test="backup-export"
          @click="exportBackup"
        />
        <q-file
          v-model="file"
          outlined
          dense
          hide-bottom-space
          class="w-72"
          label="Obnovit ze zálohy"
          accept=".json,application/json"
          :loading="previewing"
          data-test="backup-file"
          @update:model-value="preview"
        />
      </div>
    </div>

    <q-dialog v-model="dialog" persistent>
      <q-card class="w-full max-w-xl">
        <div class="p-4 flex flex-col gap-3">
          <h2 class="text-lg font-semibold">Náhled obnovy nastavení</h2>
          <table class="w-full text-sm" data-test="backup-summary">
            <thead>
              <tr class="text-left">
                <th>Sekce</th>
                <th class="text-right">Nové</th>
                <th class="text-right">Změněné</th>
                <th class="text-right">Beze změny</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="section in summary?.sections" :key="section.key">
                <td>{{ section.key }}</td>
                <td class="text-right">{{ section.created }}</td>
                <td class="text-right">{{ section.updated }}</td>
                <td class="text-right">{{ section.unchanged }}</td>
              </tr>
            </tbody>
          </table>
          <ul v-if="summary?.warnings.length" class="text-sm text-orange-600" data-test="warnings">
            <li v-for="warning in summary.warnings" :key="warning">{{ warning }}</li>
          </ul>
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
  </q-card>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesSettingsBackupExportSettings,
  warehouseApiRoutesSettingsBackupImportSettings,
  warehouseApiRoutesSettingsBackupPreviewSettingsImport,
} from '@/client/sdk.gen'
import type { SettingsBackupSummarySchema } from '@/client'
import { useApi } from '@/composables/use-api'
import { useQuasar } from 'quasar'
import { ref } from 'vue'

const { onResponse } = useApi()
const $q = useQuasar()

const file = ref<File | null>(null)
const dialog = ref(false)
const summary = ref<SettingsBackupSummarySchema>()
const exporting = ref(false)
const previewing = ref(false)
const importing = ref(false)

const download = (content: string, filename: string) => {
  const url = URL.createObjectURL(new Blob([content], { type: 'application/json' }))
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}

const exportBackup = async () => {
  exporting.value = true
  try {
    const response = onResponse(await warehouseApiRoutesSettingsBackupExportSettings())
    if (response?.data) {
      const date = new Date().toISOString().slice(0, 10)
      download(JSON.stringify(response.data, null, 2), `settings-export-${date}.json`)
    }
  } finally {
    exporting.value = false
  }
}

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
    }
  } finally {
    importing.value = false
  }
}
</script>
