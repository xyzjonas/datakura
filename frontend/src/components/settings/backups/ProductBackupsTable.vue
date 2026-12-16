<template>
  <q-table
    :rows="rows"
    :columns="columns"
    :loading="loading"
    loading-label="Načítám"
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
        <span :class="props.row.status === 'failed' ? 'text-negative' : ''">
          {{ STATUS_LABELS[props.row.status] ?? props.row.status }}
        </span>
        <q-tooltip v-if="props.row.error">{{ props.row.error }}</q-tooltip>
      </q-td>
    </template>
  </q-table>
</template>

<script setup lang="ts">
import type { ProductBackupSchema } from '@/client'
import { formatDateTimeLong } from '@/utils/date'
import type { QTableColumn } from 'quasar'
import { STATUS_LABELS, TRIGGER_LABELS, formatSize } from './product-backup'

defineProps<{ rows: ProductBackupSchema[]; loading?: boolean; creating?: boolean }>()
const emit = defineEmits<{
  create: []
  download: [backup: ProductBackupSchema]
  restore: [backup: ProductBackupSchema]
  delete: [backup: ProductBackupSchema]
}>()

const columns: QTableColumn[] = [
  { name: 'actions', field: 'id', label: 'Akce', align: 'left' },
  { name: 'created', field: 'created', label: 'Vytvořeno', align: 'left' },
  { name: 'filename', field: 'filename', label: 'Soubor', align: 'left' },
  { name: 'count', field: 'count', label: 'Produktů', align: 'left' },
  { name: 'size', field: 'size', label: 'Velikost', align: 'left' },
  { name: 'trigger', field: 'trigger', label: 'Spuštění', align: 'left' },
  { name: 'status', field: 'status', label: 'Stav', align: 'left' },
]
</script>
