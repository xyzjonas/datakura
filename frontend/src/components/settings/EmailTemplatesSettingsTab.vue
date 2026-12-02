<template>
  <div>
    <h1 class="mb-2">E-MAILOVÉ ŠABLONY</h1>
    <p class="mb-2 text-muted max-w-3xl">
      V některých místech aplikace se odesílá e-mail s dokumentem v příloze (PDF podle
      <router-link :to="{ name: 'settings', query: { tab: 'documents' } }" class="text-primary"
        >šablon dokumentů</router-link
      >). Před odesláním se vždy zobrazí okno s e-mailem, které se předvyplní hodnotami odsud a jde
      ještě upravit. Odesílá se přes
      <router-link :to="{ name: 'settings', query: { tab: 'email' } }" class="text-primary"
        >nastavený poštovní server</router-link
      >
      na pozadí, odeslání se zapíše do historie dokumentu.
    </p>
    <p class="mb-5 text-muted max-w-3xl text-sm">
      V předmětu a textu lze použít zástupné symboly, např. <code>{code}</code> - ty se nahradí
      údaji dokumentu. Prázdný odesílatel znamená odesílatele z nastavení poštovního serveru.
    </p>

    <div class="flex flex-col gap-6">
      <EmailTemplateCard
        v-for="(_, index) in templates"
        :key="templates[index]!.gate"
        v-model="templates[index]!"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { warehouseApiRoutesGateEmailsGetEmailTemplates, type EmailTemplateSchema } from '@/client'
import { useApi } from '@/composables/use-api'
import { onMounted, ref } from 'vue'
import EmailTemplateCard from './email/EmailTemplateCard.vue'

const { onResponse } = useApi()
const templates = ref<EmailTemplateSchema[]>([])

onMounted(async () => {
  const response = onResponse(await warehouseApiRoutesGateEmailsGetEmailTemplates())
  if (response?.data) templates.value = response.data
})
</script>
