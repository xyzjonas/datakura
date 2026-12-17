<template>
  <div class="text-sm" data-test="progress-label">
    <strong>{{ status.percent ?? 0 }} %</strong>
    <span v-if="stageLabel" class="text-muted ml-2">{{ stageLabel }}</span>
    <span v-if="status.stage_total" class="text-muted ml-2">
      {{ status.stage_done }} / {{ status.stage_total }}
    </span>
  </div>
</template>

<script setup lang="ts">
import type { BackupJobStatusSchema } from '@/client'
import { computed } from 'vue'
import { STAGE_LABELS } from './backup'

const props = defineProps<{ status: BackupJobStatusSchema }>()

const stageLabel = computed(() => (props.status.stage ? STAGE_LABELS[props.status.stage] : null))
</script>
