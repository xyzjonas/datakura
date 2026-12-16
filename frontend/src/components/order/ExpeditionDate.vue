<template>
  <span v-if="date" :class="{ 'text-negative': overdue }" data-test="expedition-date">
    {{ formatted }}
    <span v-if="overdue" class="font-bold" data-test="expedition-date-overdue">po termínu</span>
  </span>
  <span v-else>-</span>
</template>

<script setup lang="ts">
import { toIsoDate } from '@/utils/date'
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    /** Local calendar date `YYYY-MM-DD` */
    date?: string | null
    /** True when it is the actual (frozen) date of an already fulfilled order */
    actual?: boolean
  }>(),
  { date: null, actual: false },
)

const formatted = computed(() => {
  if (!props.date) return ''
  const [year, month, day] = props.date.split('-').map(Number)
  return new Date(year!, month! - 1, day).toLocaleDateString('cs-CZ', {
    day: 'numeric',
    month: 'numeric',
    year: 'numeric',
  })
})

// `YYYY-MM-DD` strings compare chronologically
const overdue = computed(() => !props.actual && !!props.date && props.date < toIsoDate(new Date()))
</script>
