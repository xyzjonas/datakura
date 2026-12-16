<template>
  <div class="flex flex-col gap-6">
    <section>
      <h2 class="mb-2 text-lg font-semibold uppercase">Plán</h2>
      <ProductBackupSchedule
        v-if="schedule"
        v-model="schedule"
        :loading="savingSchedule"
        :last-run-at="lastRunAt"
        @save="saveSchedule"
      />
    </section>

    <section>
      <h2 class="mb-2 text-lg font-semibold uppercase">Zálohy</h2>
      <BackupsTable
        :rows="backups"
        :loading="loading"
        :creating="creating"
        :job="job"
        counted
        @create="createBackup"
        @download="downloadBackup"
        @restore="askRestore"
        @delete="askDelete"
      />
    </section>
  </div>

  <ConfirmDialog v-model:show="showRestoreDialog" title="Obnovit produkty?" @confirm="restore">
    <p>
      Soubor
      <strong>{{ target?.filename }}</strong>
      se naimportuje jako import z Excelu: produkty se párují podle kódu, existující se upraví,
      chybějící se vytvoří. Žádný produkt se nesmaže.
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
    title="Obnova produktů ze zálohy"
    :status="job"
  >
    <template #result="{ result }">
      <ProductImportResult :result="result as unknown as ProductSpreadsheetResultSchema" />
    </template>
  </BackupRestoreDialog>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesProductBackupsCreateProductBackup,
  warehouseApiRoutesProductBackupsDeleteProductBackup,
  warehouseApiRoutesProductBackupsDownloadProductBackup,
  warehouseApiRoutesProductBackupsGetProductBackupSchedule,
  warehouseApiRoutesProductBackupsGetProductBackups,
  warehouseApiRoutesProductBackupsRestoreProductBackup,
  warehouseApiRoutesProductBackupsUpdateProductBackupSchedule,
  type ProductBackupSchema,
  type ProductBackupScheduleUpdateSchema,
  type ProductSpreadsheetResultSchema,
} from '@/client'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import { useApi } from '@/composables/use-api'
import { useBackupTracking } from '@/composables/use-backup-job'
import ProductImportResult from '@/components/product/ProductImportResult.vue'
import { useQuasar } from 'quasar'
import { onMounted, ref } from 'vue'
import ProductBackupSchedule from './ProductBackupSchedule.vue'
import BackupRestoreDialog from './BackupRestoreDialog.vue'
import BackupsTable from './BackupsTable.vue'

const $q = useQuasar()
const { onResponse } = useApi()

const backups = ref<ProductBackupSchema[]>([])
const schedule = ref<ProductBackupScheduleUpdateSchema>()
const lastRunAt = ref<string | null>(null)
const loading = ref(false)
const creating = ref(false)
const savingSchedule = ref(false)

const target = ref<ProductBackupSchema | null>(null)
const showRestoreDialog = ref(false)
const showDeleteDialog = ref(false)
const showRestoreProgress = ref(false)

const fetchBackups = async () => {
  loading.value = true
  try {
    const data = onResponse(await warehouseApiRoutesProductBackupsGetProductBackups())
    if (data) {
      backups.value = data.data
    }
  } finally {
    loading.value = false
  }
}

const fetchSchedule = async () => {
  const data = onResponse(await warehouseApiRoutesProductBackupsGetProductBackupSchedule())
  if (data) {
    const { last_run_at, ...form } = data.data
    schedule.value = form
    lastRunAt.value = last_run_at ?? null
  }
}

onMounted(() => Promise.all([fetchBackups(), fetchSchedule()]))

// the restore takes a safety backup first - it shows up in the table
const { status: job, follow } = useBackupTracking(backups, fetchBackups)

const saveSchedule = async () => {
  if (!schedule.value) {
    return
  }
  savingSchedule.value = true
  try {
    const data = onResponse(
      await warehouseApiRoutesProductBackupsUpdateProductBackupSchedule({ body: schedule.value }),
    )
    if (data) {
      $q.notify({ type: 'positive', message: 'Plán zálohování uložen' })
      await fetchSchedule()
    }
  } finally {
    savingSchedule.value = false
  }
}

const createBackup = async () => {
  creating.value = true
  try {
    const data = onResponse(await warehouseApiRoutesProductBackupsCreateProductBackup())
    if (data) {
      $q.notify({ type: 'info', message: 'Záloha katalogu byla zařazena do fronty' })
      await fetchBackups()
      follow(data.data.job_id)
    }
  } finally {
    creating.value = false
  }
}

const downloadBackup = async (backup: ProductBackupSchema) => {
  const response = await warehouseApiRoutesProductBackupsDownloadProductBackup({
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

const askRestore = (backup: ProductBackupSchema) => {
  target.value = backup
  showRestoreDialog.value = true
}

const askDelete = (backup: ProductBackupSchema) => {
  target.value = backup
  showDeleteDialog.value = true
}

const restore = async () => {
  if (!target.value) {
    return
  }
  const data = onResponse(
    await warehouseApiRoutesProductBackupsRestoreProductBackup({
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
  const response = await warehouseApiRoutesProductBackupsDeleteProductBackup({
    path: { backup_id: target.value.id },
  })
  if (onResponse(response)) {
    target.value = null
    await fetchBackups()
  }
}
</script>
