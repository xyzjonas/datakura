<template>
  <div>
    <h1 class="mb-2">E-MAIL</h1>
    <p class="mb-5 text-muted max-w-3xl">
      Připojení k poštovnímu (SMTP) serveru, přes které aplikace odesílá e-maily, např. objednávky a
      nabídky s dokumenty v příloze. Odesílání standardně běží na pozadí (Celery).
    </p>

    <div class="flex flex-col gap-10">
      <EmailServerForm v-model="settings" :loading="loading" />
      <EmailTestPanel :configured="settings?.is_configured ?? false" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { warehouseApiRoutesEmailGetEmailSettings, type EmailSettingsSchema } from '@/client'
import { useApi } from '@/composables/use-api'
import { onMounted, ref } from 'vue'
import EmailServerForm from './email/EmailServerForm.vue'
import EmailTestPanel from './email/EmailTestPanel.vue'

const { onResponse } = useApi()

const settings = ref<EmailSettingsSchema | null>(null)
const loading = ref(false)

onMounted(async () => {
  loading.value = true
  try {
    const response = onResponse(await warehouseApiRoutesEmailGetEmailSettings())
    if (response?.data) settings.value = response.data
  } finally {
    loading.value = false
  }
})
</script>
