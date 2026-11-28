<template>
  <q-card flat bordered class="rounded-md">
    <div class="p-4 flex flex-col gap-3">
      <p class="text-sm text-muted">
        Koeficient, kterým se vynásobí nová nákupní cena při příjmu objednávky (OV). Tlačítko
        „Automaticky zvýšit“ u položky pak doplní prodejní cenu = nová nákupní cena × koeficient.
        Např. 1,25 = nákupní cena + 25 %. 0 = nenastaveno.
      </p>
      <div class="flex items-center gap-3">
        <q-input
          v-model.number="input"
          type="number"
          outlined
          dense
          min="0"
          step="0.01"
          label="Koeficient prodejní ceny"
          class="w-64"
          hide-bottom-space
          :loading="loading"
          :error="!isValid"
          error-message="Neplatná hodnota (0 až 1000)"
          data-test="coefficient-input"
        />
        <q-btn
          unelevated
          color="primary"
          label="uložit"
          :loading="saving"
          :disable="!isValid || input === saved"
          @click="save"
        />
      </div>
      <div v-if="isValid && input > 0" class="text-sm text-muted" data-test="coefficient-hint">
        Odpovídá přirážce {{ Number(((input - 1) * 100).toFixed(2)) }} %
      </div>
    </div>
  </q-card>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesSettingsGetGlobalSettings,
  warehouseApiRoutesSettingsUpdateGlobalSettings,
} from '@/client'
import { setSellingPriceCoefficient } from '@/composables/use-selling-price-coefficient'
import { useApi } from '@/composables/use-api'
import { useQuasar } from 'quasar'
import { computed, onMounted, ref } from 'vue'

const { onResponse } = useApi()
const $q = useQuasar()

const input = ref(0)
const saved = ref(0)
const loading = ref(false)
const saving = ref(false)

const isValid = computed(
  () =>
    typeof input.value === 'number' &&
    Number.isFinite(input.value) &&
    input.value >= 0 &&
    input.value <= 1000,
)

const apply = (value: number) => {
  saved.value = value
  input.value = value
  setSellingPriceCoefficient(value)
}

onMounted(async () => {
  loading.value = true
  try {
    const response = onResponse(await warehouseApiRoutesSettingsGetGlobalSettings())
    if (response?.data) apply(response.data.selling_price_coefficient)
  } finally {
    loading.value = false
  }
})

const save = async () => {
  saving.value = true
  try {
    const response = onResponse(
      await warehouseApiRoutesSettingsUpdateGlobalSettings({
        body: { selling_price_coefficient: input.value },
      }),
    )
    if (response?.data) {
      apply(response.data.selling_price_coefficient)
      $q.notify({ type: 'positive', message: 'Koeficient prodejní ceny uložen' })
    }
  } finally {
    saving.value = false
  }
}
</script>
