<template>
  <q-btn
    flat
    round
    dense
    :size="size"
    :icon="incognitoMode ? 'sym_o_visibility_off' : 'sym_o_visibility'"
    :class="incognitoMode ? 'opacity-60' : 'opacity-40'"
    aria-label="Režim pro zákazníka"
    data-test="incognito-toggle"
    @click="incognitoMode = !incognitoMode"
  >
    <q-tooltip> Inkognito režim, skryje citlivé informace (marže, zisk, atp...) </q-tooltip>
  </q-btn>
</template>

<script setup lang="ts">
import { useAppSettings } from '@/composables/use-app-settings'

defineProps<{ size?: string }>()

const { incognitoMode } = useAppSettings()
</script>
