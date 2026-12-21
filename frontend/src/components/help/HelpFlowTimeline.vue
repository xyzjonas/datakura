<template>
  <q-timeline color="primary" layout="dense" class="m-0" data-test="help-timeline">
    <q-timeline-entry v-for="step in steps" :key="step.id" :icon="step.icon">
      <HelpStepCard :step="step" />
    </q-timeline-entry>
  </q-timeline>
</template>

<script setup lang="ts">
import HelpStepCard from '@/components/help/HelpStepCard.vue'
import type { HelpStep } from '@/constants/help/types'

defineProps<{ steps: HelpStep[] }>()
</script>
