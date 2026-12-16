<template>
  <q-form class="flex flex-wrap items-center gap-3" @submit="emit('save')">
    <q-toggle v-model="schedule.enabled" label="Plánovaná záloha" data-test="enabled" />
    <q-select
      :model-value="schedule.frequency"
      :options="FREQUENCY_OPTIONS"
      emit-value
      map-options
      outlined
      dense
      label="Četnost"
      class="w-40"
      data-test="frequency"
      @update:model-value="schedule = withFrequency(schedule, $event)"
    />
    <q-select
      v-if="schedule.frequency === 'weekly'"
      v-model="schedule.weekday"
      :options="WEEKDAY_OPTIONS"
      emit-value
      map-options
      outlined
      dense
      label="Den v týdnu"
      class="w-40"
      data-test="weekday"
    />
    <q-select
      v-if="schedule.frequency === 'monthly'"
      v-model="schedule.day_of_month"
      :options="DAYS_OF_MONTH"
      outlined
      dense
      label="Den v měsíci"
      class="w-40"
      data-test="day-of-month"
    />
    <q-input v-model="time" outlined dense type="time" label="Čas" class="w-32" data-test="time" />
    <q-btn
      type="submit"
      unelevated
      color="primary"
      label="uložit"
      :loading="loading"
      data-test="save"
    />
  </q-form>
  <p class="mt-2 text-sm text-muted" data-test="description">
    {{ schedule.enabled ? describeSchedule(schedule) : 'Plánovaná záloha je vypnutá' }}
    <span v-if="lastRunAt"> · naposledy {{ formatDateTimeLong(lastRunAt) }}</span>
  </p>
</template>

<script setup lang="ts">
import type { ProductBackupScheduleUpdateSchema } from '@/client'
import { formatDateTimeLong } from '@/utils/date'
import { computed } from 'vue'
import {
  DAYS_OF_MONTH,
  FREQUENCY_OPTIONS,
  WEEKDAY_OPTIONS,
  describeSchedule,
  formatTime,
  parseTime,
  withFrequency,
} from './product-backup'

const schedule = defineModel<ProductBackupScheduleUpdateSchema>({ required: true })
defineProps<{ loading?: boolean; lastRunAt?: string | null }>()
const emit = defineEmits<{ save: [] }>()

const time = computed({
  get: () => formatTime(schedule.value.hour ?? 2, schedule.value.minute ?? 0),
  set: (value: string) => {
    const parsed = parseTime(value)
    if (parsed) {
      schedule.value = { ...schedule.value, ...parsed }
    }
  },
})
</script>
