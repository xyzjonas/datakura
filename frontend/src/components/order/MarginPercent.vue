<template>
  <span
    v-if="!incognitoMode"
    :class="['font-medium', margin.amount >= 0 && !danger ? 'text-green-600' : 'text-red']"
  >
    {{ markup ? formatMarkupPercent(margin) : formatMarginPercent(margin) }}
  </span>
  <span v-else />
</template>

<script setup lang="ts">
import { useAppSettings } from '@/composables/use-app-settings'
import { formatMarginPercent, formatMarkupPercent, type Margin } from '@/utils/margin'

/** Shows marže (% of selling price) by default, přirážka (% on top of purchase price) with `markup`. */
const { incognitoMode } = useAppSettings()
defineProps<{
  margin: Margin
  markup?: boolean
  /** Below the minimum allowed profit - red even when still positive. */
  danger?: boolean
}>()
</script>
