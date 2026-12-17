<template>
  <q-table
    :rows="rows"
    :columns="columns"
    :loading="pending"
    loading-label="Probíhá záloha"
    flat
    no-data-label="Zatím žádné zálohy"
    class="bg-transparent"
    hide-pagination
    :pagination="{ rowsPerPage: -1 }"
    data-test="table"
  >
    <template #top-right>
      <q-btn
        color="primary"
        unelevated
        label="nová záloha"
        icon="add"
        :loading="creating"
        data-test="create"
        @click="emit('create')"
      />
    </template>

    <template #body-cell-actions="props">
      <q-td auto-width>
        <div class="flex items-center gap-3 flex-nowrap">
          <q-btn
            flat
            dense
            round
            icon="download"
            size="sm"
            :disable="props.row.status !== 'succeeded'"
            data-test="download"
            @click="emit('download', props.row)"
          >
            <q-tooltip>Stáhnout</q-tooltip>
          </q-btn>
          <q-btn
            flat
            dense
            round
            icon="restore"
            size="sm"
            :disable="props.row.status !== 'succeeded'"
            data-test="restore"
            @click="emit('restore', props.row)"
          >
            <q-tooltip>Obnovit</q-tooltip>
          </q-btn>
          <q-btn
            flat
            dense
            round
            icon="delete"
            size="sm"
            color="negative"
            data-test="delete"
            @click="emit('delete', props.row)"
          >
            <q-tooltip>Smazat</q-tooltip>
          </q-btn>
        </div>
      </q-td>
    </template>

    <template #body-cell-created="props">
      <q-td>{{ formatDateTimeLong(props.row.created) }}</q-td>
    </template>

    <template #body-cell-size="props">
      <q-td>{{ formatSize(props.row.size) }}</q-td>
    </template>

    <template #body-cell-trigger="props">
      <q-td>{{ TRIGGER_LABELS[props.row.trigger] ?? props.row.trigger }}</q-td>
    </template>

    <template #body-cell-status="props">
      <q-td>
        <div v-if="isTracked(props.row)" class="min-w-32" data-test="row-progress">
          <q-linear-progress :value="(job?.percent ?? 0) / 100" rounded size="6px" />
          <BackupJobProgress v-if="job" :status="job" />
        </div>
        <template v-else>
          <span :class="props.row.status === 'failed' ? 'text-negative' : ''">
            {{ STATUS_LABELS[props.row.status] ?? props.row.status }}
          </span>
          <q-tooltip v-if="props.row.error">{{ props.row.error }}</q-tooltip>
        </template>
      </q-td>
    </template>
  </q-table>
</template>

<script setup lang="ts" generic="T extends BackupRow">
import type { BackupJobStatusSchema } from '@/client'
import { formatDateTimeLong } from '@/utils/date'
import type { QTableColumn } from 'quasar'
import { computed } from 'vue'
import BackupJobProgress from './BackupJobProgress.vue'
import { STATUS_LABELS, TRIGGER_LABELS, formatSize, type BackupRow } from './backup'

const props = defineProps<{
  rows: T[]
  creating?: boolean
  /** the task that is being followed, its row shows the live progress */
  job?: BackupJobStatusSchema | null
  /** show the number of records (products) in the backup */
  counted?: boolean
}>()
const emit = defineEmits<{
  create: []
  download: [backup: T]
  restore: [backup: T]
  delete: [backup: T]
}>()

/** true while at least one backup of the table is still running */
const pending = computed(() => props.rows.some((row) => row.status === 'running'))

const isTracked = (row: BackupRow) =>
  row.status === 'running' && !!props.job && props.job.job_id === row.job_id

const columns = computed<QTableColumn[]>(() => [
  { name: 'actions', field: 'id', label: 'Akce', align: 'left' },
  { name: 'created', field: 'created', label: 'Vytvořeno', align: 'left' },
  { name: 'filename', field: 'filename', label: 'Soubor', align: 'left' },
  ...(props.counted
    ? [{ name: 'count', field: 'count', label: 'Produktů', align: 'left' } as QTableColumn]
    : []),
  { name: 'size', field: 'size', label: 'Velikost', align: 'left' },
  { name: 'trigger', field: 'trigger', label: 'Spuštění', align: 'left' },
  { name: 'status', field: 'status', label: 'Stav', align: 'left' },
])
</script>
