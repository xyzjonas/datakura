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
      <ProductBackupsTable
        :rows="backups"
        :loading="loading"
        :creating="creating"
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

  <ProductRestoreDialog
    v-if="restoreStatus"
    v-model="showRestoreProgress"
    :status="restoreStatus"
  />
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
} from '@/client'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import { useApi } from '@/composables/use-api'
import { useProductImportJob } from '@/composables/use-product-import-job'
import { useQuasar } from 'quasar'
import { computed, onMounted, ref, watch } from 'vue'
import ProductBackupSchedule from './ProductBackupSchedule.vue'
import ProductBackupsTable from './ProductBackupsTable.vue'
import ProductRestoreDialog from './ProductRestoreDialog.vue'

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

const { status: importStatus, follow } = useProductImportJob()
const restoreStatus = computed(() => importStatus.value)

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

// a queued backup finishes in the worker - refresh while any is still running
let refreshTimer: ReturnType<typeof setTimeout> | undefined
watch(backups, (rows) => {
  clearTimeout(refreshTimer)
  if (rows.some((row) => row.status === 'running')) {
    refreshTimer = setTimeout(fetchBackups, 2000)
  }
})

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
    if (onResponse(await warehouseApiRoutesProductBackupsCreateProductBackup())) {
      $q.notify({ type: 'info', message: 'Záloha katalogu byla zařazena do fronty' })
      await fetchBackups()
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

// the restore takes a safety backup first - it shows up in the table
watch(
  () => importStatus.value?.state,
  (state) => {
    if (state === 'succeeded' || state === 'failed') {
      void fetchBackups()
    }
  },
)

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
