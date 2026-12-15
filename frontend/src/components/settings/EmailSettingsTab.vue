<template>
  <div>
    <h1 class="mb-2">E-MAIL</h1>
    <p class="mb-5 text-muted max-w-3xl">
      Poštovní (SMTP) účty, přes které aplikace odesílá e-maily, např. objednávky a nabídky s
      dokumenty v příloze. Výchozí účet se použije, pokud šablona nemá vlastní; v odesílacím dialogu
      jde účet vždy změnit. Odesílání standardně běží na pozadí (Celery).
    </p>

    <div class="flex flex-col gap-10">
      <EmailAccountsPanel />
      <EmailTestPanel />
    </div>
  </div>
</template>

<script setup lang="ts">
import EmailAccountsPanel from './email/EmailAccountsPanel.vue'
import EmailTestPanel from './email/EmailTestPanel.vue'
</script>
