<template>
  <div class="flex flex-col gap-2 pb-6" data-test="help-step">
    <h2 class="text-lg font-600">{{ step.title }}</h2>
    <p class="text-sm leading-relaxed">{{ step.description }}</p>
    <div v-if="step.sideEffects?.length" class="flex flex-col gap-1">
      <span class="text-xs font-600 uppercase text-muted tracking-wide">Co se stane</span>
      <ul class="list-disc pl-5 text-sm flex flex-col gap-0.5">
        <li v-for="effect in step.sideEffects" :key="effect">{{ effect }}</li>
      </ul>
    </div>
    <div v-if="step.settings?.length" class="flex flex-col gap-1">
      <span class="text-xs font-600 uppercase text-muted tracking-wide">Co lze nastavit</span>
      <ul class="flex flex-col gap-1">
        <li v-for="s in step.settings" :key="s.label" class="flex flex-wrap items-center gap-2">
          <HelpSettingLink :setting="s" />
          <span class="text-xs text-muted">{{ s.description }}</span>
        </li>
      </ul>
    </div>
  </div>
</template>

<script setup lang="ts">
import HelpSettingLink from '@/components/help/HelpSettingLink.vue'
import type { HelpStep } from '@/constants/help/types'

defineProps<{ step: HelpStep }>()
</script>
