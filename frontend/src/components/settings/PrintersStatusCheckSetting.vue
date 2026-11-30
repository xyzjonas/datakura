<template>
  <q-card flat bordered class="rounded-md mb-5">
    <div class="p-4 flex flex-col gap-3">
      <p class="text-sm text-muted max-w-3xl">
        Dostupnost nastavených tiskáren se na pozadí pravidelně ověřuje (spojení s tiskárnou). Stav
        je vidět v tabulce níže.
      </p>
      <div class="flex flex-wrap items-center gap-3">
        <q-toggle v-model="enabled" label="Pravidelná kontrola" color="primary" />
        <q-input
          v-model.number="minutes"
          outlined
          dense
          type="number"
          min="1"
          max="1440"
          label="Interval kontroly (minuty)"
          class="w-64"
          hide-bottom-space
          :disable="!enabled"
          :loading="loading"
        />
        <q-btn
          unelevated
          color="primary"
          label="uložit"
          :loading="saving"
          :disable="!changed || !minutes || minutes < 1"
          @click="save"
        />
      </div>
    </div>
  </q-card>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesPrintersGetPrintersSettings,
  warehouseApiRoutesPrintersUpdatePrintersSettings,
  type PrintersSettingsSchema,
} from '@/client'
import { useApi } from '@/composables/use-api'
import { useQuasar } from 'quasar'
import { computed, onMounted, ref } from 'vue'

const emit = defineEmits<{ (e: 'saved'): void }>()

const { onResponse } = useApi()
const $q = useQuasar()

const enabled = ref(true)
const minutes = ref(5)
const saved = ref<PrintersSettingsSchema>({
  status_check_enabled: true,
  status_check_interval_minutes: 5,
})
const loading = ref(false)
const saving = ref(false)

const changed = computed(
  () =>
    enabled.value !== saved.value.status_check_enabled ||
    minutes.value !== saved.value.status_check_interval_minutes,
)

const apply = (value: PrintersSettingsSchema) => {
  saved.value = value
  enabled.value = value.status_check_enabled ?? true
  minutes.value = value.status_check_interval_minutes ?? 5
}

onMounted(async () => {
  loading.value = true
  try {
    const response = onResponse(await warehouseApiRoutesPrintersGetPrintersSettings())
    if (response?.data) apply(response.data)
  } finally {
    loading.value = false
  }
})

const save = async () => {
  saving.value = true
  try {
    const response = onResponse(
      await warehouseApiRoutesPrintersUpdatePrintersSettings({
        body: {
          status_check_enabled: enabled.value,
          status_check_interval_minutes: minutes.value,
        },
      }),
    )
    if (response?.data) {
      apply(response.data)
      emit('saved')
      $q.notify({ type: 'positive', message: 'Nastavení tisku uloženo' })
    }
  } finally {
    saving.value = false
  }
}
</script>
