<template>
  <div class="flex flex-col gap-4">
    <p class="text-sm text-muted max-w-3xl">
      Záloha uloží veškeré nastavení aplikace (kromě uživatelů, účtu a importu dat) do souboru na
      serveru. Obnova nastavení doplní a aktualizuje podle názvů a kódů, nic nemaže. Heslo k SMTP
      serveru se nezálohuje, po obnovení je nutné ho zadat znovu.
    </p>

    <BackupsTable
      :rows="backups"
      :loading="loading"
      :creating="creating"
      :job="job"
      @create="createBackup"
      @download="downloadBackup"
      @restore="askRestore"
      @delete="askDelete"
    />

    <SettingsUploadRestore @imported="fetchBackups" />
  </div>

  <ConfirmDialog v-model:show="showRestoreDialog" title="Obnovit nastavení?" @confirm="restore">
    <p>
      Soubor
      <strong>{{ target?.filename }}</strong>
      se naimportuje do nastavení: existující položky se upraví, chybějící se vytvoří. Nic se
      nesmaže.
    </p>
    <p class="mt-2 text-muted">Před obnovou se automaticky vytvoří záloha aktuálního stavu.</p>
  </ConfirmDialog>

  <ConfirmDialog v-model:show="showDeleteDialog" title="Smazat zálohu?" @confirm="remove">
    <p>
      Opravdu smazat zálohu
      <strong>{{ target?.filename || `#${target?.id}` }}</strong>
      ? Soubor bude odstraněn.
    </p>
  </ConfirmDialog>

  <BackupRestoreDialog
    v-if="job"
    v-model="showRestoreProgress"
    title="Obnova nastavení ze zálohy"
    :status="job"
  >
    <template #result="{ result }">
      <SettingsRestoreSummary :summary="result as unknown as SettingsBackupSummarySchema" />
    </template>
  </BackupRestoreDialog>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesSettingsBackupsCreateSettingsBackup,
  warehouseApiRoutesSettingsBackupsDeleteSettingsBackup,
  warehouseApiRoutesSettingsBackupsDownloadSettingsBackup,
  warehouseApiRoutesSettingsBackupsGetSettingsBackups,
  warehouseApiRoutesSettingsBackupsRestoreSettingsBackup,
  type SettingsBackupSchema,
  type SettingsBackupSummarySchema,
} from '@/client'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import { useApi } from '@/composables/use-api'
import { useBackupTracking } from '@/composables/use-backup-job'
import { useQuasar } from 'quasar'
import { onMounted, ref } from 'vue'
import BackupRestoreDialog from './BackupRestoreDialog.vue'
import BackupsTable from './BackupsTable.vue'
import SettingsRestoreSummary from './SettingsRestoreSummary.vue'
import SettingsUploadRestore from './SettingsUploadRestore.vue'

const $q = useQuasar()
const { onResponse } = useApi()

const backups = ref<SettingsBackupSchema[]>([])
const loading = ref(false)
const creating = ref(false)

const target = ref<SettingsBackupSchema | null>(null)
const showRestoreDialog = ref(false)
const showDeleteDialog = ref(false)
const showRestoreProgress = ref(false)

const fetchBackups = async () => {
  loading.value = true
  try {
    const data = onResponse(await warehouseApiRoutesSettingsBackupsGetSettingsBackups())
    if (data) {
      backups.value = data.data
    }
  } finally {
    loading.value = false
  }
}

onMounted(fetchBackups)

// the restore takes a safety backup first - it shows up in the table
const { status: job, follow } = useBackupTracking(backups, fetchBackups)

const createBackup = async () => {
  creating.value = true
  try {
    const data = onResponse(await warehouseApiRoutesSettingsBackupsCreateSettingsBackup())
    if (data) {
      $q.notify({ type: 'info', message: 'Záloha nastavení byla zařazena do fronty' })
      await fetchBackups()
      follow(data.data.job_id)
    }
  } finally {
    creating.value = false
  }
}

const downloadBackup = async (backup: SettingsBackupSchema) => {
  const response = await warehouseApiRoutesSettingsBackupsDownloadSettingsBackup({
    path: { backup_id: backup.id },
  })
  if (response.error) {
    onResponse(response)
    return
  }
  const blobUrl = URL.createObjectURL(response.data as unknown as Blob)
  const link = document.createElement('a')
  link.href = blobUrl
  link.download = backup.filename
  link.click()
  URL.revokeObjectURL(blobUrl)
}

const askRestore = (backup: SettingsBackupSchema) => {
  target.value = backup
  showRestoreDialog.value = true
}

const askDelete = (backup: SettingsBackupSchema) => {
  target.value = backup
  showDeleteDialog.value = true
}

const restore = async () => {
  if (!target.value) {
    return
  }
  const data = onResponse(
    await warehouseApiRoutesSettingsBackupsRestoreSettingsBackup({
      path: { backup_id: target.value.id },
    }),
  )
  if (data) {
    follow(data.data.job_id)
    showRestoreProgress.value = true
  }
}

const remove = async () => {
  if (!target.value) {
    return
  }
  const response = await warehouseApiRoutesSettingsBackupsDeleteSettingsBackup({
    path: { backup_id: target.value.id },
  })
  if (onResponse(response)) {
    target.value = null
    await fetchBackups()
  }
}
</script>
