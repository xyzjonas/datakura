<template>
  <div v-if="enabled" class="mt-3 flex flex-col gap-1" data-test="print-receipt-option">
    <span class="text-sm text-muted">Příjemka se po vytvoření automaticky vytiskne.</span>
    <q-checkbox v-model="print" dense label="Vytisknout příjemku" />
  </div>
</template>

<script setup lang="ts">
import { warehouseApiRoutesSettingsGetGlobalSettings } from '@/client'
import { useApi } from '@/composables/use-api'
import { onMounted, ref } from 'vue'

/**
 * Notice + override of the příjemka auto-print for the dialogs that create one.
 * v-model: `true`/`false` = explicit choice, `null` = the setting is off, nothing to override
 * (the backend then follows the global setting).
 */
const print = defineModel<boolean | null>({ default: null })

const { onResponse } = useApi()
const enabled = ref(false)

onMounted(async () => {
  const response = onResponse(await warehouseApiRoutesSettingsGetGlobalSettings())
  if (response?.data?.auto_print_goods_receipt) {
    enabled.value = true
    print.value = true
  }
})
</script>
