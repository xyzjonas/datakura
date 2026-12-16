<template>
  <q-card flat bordered class="rounded-md">
    <div class="p-4 flex flex-col gap-3">
      <p class="text-sm text-muted">
        Doba doručení v pracovních dnech pro typy dopravy, které nemají vlastní hodnotu. Plánovaná
        expedice objednávky = požadovaný termín dodání minus tyto pracovní dny (bez víkendů a
        státních svátků).
      </p>
      <div class="flex items-center gap-3">
        <q-input
          v-model.number="days"
          type="number"
          outlined
          dense
          min="0"
          step="1"
          label="Výchozí doba doručení (pracovní dny)"
          class="w-72"
          hide-bottom-space
          :loading="loading"
        />
        <q-btn
          unelevated
          color="primary"
          label="uložit"
          :loading="saving"
          :disable="!isValid || days === savedValue"
          @click="save"
        />
      </div>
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
import { computed, onMounted, ref } from 'vue'

const { onResponse } = useApi()
const $q = useQuasar()

const days = ref(1)
const savedValue = ref(1)
const loading = ref(false)
const saving = ref(false)

const isValid = computed(() => Number.isInteger(days.value) && days.value >= 0)

const apply = (value: number) => {
  days.value = value
  savedValue.value = value
}

onMounted(async () => {
  loading.value = true
  try {
    const response = onResponse(await warehouseApiRoutesSettingsGetGlobalSettings())
    if (response?.data) apply(response.data.default_delivery_days ?? 1)
  } finally {
    loading.value = false
  }
})

const save = async () => {
  saving.value = true
  try {
    const response = onResponse(
      await warehouseApiRoutesSettingsUpdateGlobalSettings({
        body: { default_delivery_days: days.value },
      }),
    )
    if (response?.data) {
      apply(response.data.default_delivery_days ?? 1)
      $q.notify({ type: 'positive', message: 'Výchozí doba doručení uložena' })
    }
  } finally {
    saving.value = false
  }
}
</script>
