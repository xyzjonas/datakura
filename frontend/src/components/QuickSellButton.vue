<template>
  <div class="flex flex-col gap-2">
    <q-btn
      unelevated
      no-caps
      color="deep-purple-6"
      icon="sym_o_bolt"
      label="Rychlá objednávka"
      :loading="loading"
      class="touch-btn"
      data-test="quick-sell-start"
      @click="start(customerCode)"
    />
    <div
      v-if="error"
      role="alert"
      class="rounded bg-red-1 text-negative p-3 text-base font-bold"
      data-test="quick-sell-error"
    >
      {{ error }}
    </div>
  </div>
</template>

<script setup lang="ts">
import { useQuickSell } from '@/composables/use-quick-sell'

/** Starts a quick sale (rychlý prodej) for the customer and opens its výdejka. */
defineProps<{ customerCode: string }>()

const { loading, error, start } = useQuickSell()
</script>
