<template>
  <q-badge
    v-if="!incognitoMode"
    color="negative"
    class="px-2 py-1"
    data-test="below-minimum-profit"
  >
    <q-icon name="sym_o_trending_down" size="1rem" class="mr-1" />
    zisk pod minimem
  </q-badge>
</template>

<script setup lang="ts">
import { useAppSettings } from '@/composables/use-app-settings'

const { incognitoMode } = useAppSettings()
</script>
