<template>
  <q-card flat bordered class="rounded-md">
    <div class="p-4 flex flex-col gap-3">
      <p class="text-sm text-muted">
        Po vytvoření příjemky se automaticky vytiskne na výchozí tiskárně dokumentů přihlášeného
        uživatele. Při vytváření ji lze vždy ručně vypnout (nebo zapnout). Bez výchozí tiskárny se
        pouze zobrazí upozornění.
      </p>
      <q-toggle
        v-model="enabled"
        color="primary"
        label="Automaticky tisknout příjemku"
        :disable="loading || saving"
        data-test="auto-print-goods-receipt"
        @update:model-value="save"
      />
    </div>
  </q-card>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesSettingsGetGlobalSettings,
  warehouseApiRoutesSettingsUpdateGlobalSettings,
} from '@/client'
import { useApi } from '@/composables/use-api'
import { useQuasar } from 'quasar'
import { onMounted, ref } from 'vue'

const { onResponse } = useApi()
const $q = useQuasar()

const enabled = ref(false)
const loading = ref(false)
const saving = ref(false)

onMounted(async () => {
  loading.value = true
  try {
    const response = onResponse(await warehouseApiRoutesSettingsGetGlobalSettings())
    if (response?.data) enabled.value = response.data.auto_print_goods_receipt ?? false
  } finally {
    loading.value = false
  }
})

const save = async (value: boolean) => {
  saving.value = true
  try {
    const response = onResponse(
      await warehouseApiRoutesSettingsUpdateGlobalSettings({
        body: { auto_print_goods_receipt: value },
      }),
    )
    if (response?.data) {
      enabled.value = response.data.auto_print_goods_receipt ?? false
      $q.notify({ type: 'positive', message: 'Nastavení automatického tisku příjemky uloženo' })
    } else {
      // the save failed - show what is really stored
      enabled.value = !value
    }
  } finally {
    saving.value = false
  }
}
</script>
