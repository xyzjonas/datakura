<template>
  <span
    v-if="!incognitoMode"
    :class="['font-medium', margin.amount >= 0 && !danger ? 'text-green-600' : 'text-red']"
  >
    {{ formatMargin(margin) }}<template v-if="currency"> {{ currency }}</template>
  </span>
  <span v-else />
</template>

<script setup lang="ts">
import { useAppSettings } from '@/composables/use-app-settings'
import { formatMargin, type Margin } from '@/utils/margin'

const { incognitoMode } = useAppSettings()
defineProps<{
  margin: Margin
  currency?: string
  /** Below the minimum allowed profit - red even when still positive. */
  danger?: boolean
}>()
</script>
