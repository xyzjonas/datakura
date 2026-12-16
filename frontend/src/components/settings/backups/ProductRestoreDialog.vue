<template>
  <q-dialog v-model="open" persistent>
    <q-card class="w-full max-w-2xl">
      <q-card-section class="flex items-center gap-3">
        <h2 class="text-lg font-semibold uppercase">Obnova produktů ze zálohy</h2>
        <q-space />
        <q-btn v-close-popup flat round dense icon="sym_o_close" :disable="running" />
      </q-card-section>

      <q-card-section class="flex flex-col gap-3">
        <q-linear-progress
          :value="status.state === 'pending' ? undefined : (status.percent ?? 0) / 100"
          :indeterminate="status.state === 'pending'"
          rounded
          size="10px"
          data-test="progress"
        />
        <div v-if="status.state === 'running'" class="text-sm" data-test="progress-label">
          <strong>{{ status.percent ?? 0 }} %</strong>
          <span class="text-muted ml-2"
            >{{ status.stage_done }} / {{ status.stage_total }} řádků</span
          >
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
      </q-card-section>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import type { ProductSpreadsheetJobStatusSchema } from '@/client'
import ProductImportResult from '@/components/product/ProductImportResult.vue'
import { computed } from 'vue'

const open = defineModel<boolean>({ required: true })
const props = defineProps<{ status: ProductSpreadsheetJobStatusSchema }>()

const running = computed(() => props.status.state === 'pending' || props.status.state === 'running')
</script>
