<template>
  <q-banner
    v-if="issues.length"
    rounded
    :class="hasError ? 'bg-red-1 text-red-9' : 'bg-amber-1 text-amber-9'"
    data-test="payment-qr-banner"
  >
    <template #avatar>
      <q-icon name="sym_o_qr_code_2" :color="hasError ? 'negative' : 'warning'" />
    </template>
    <div class="font-semibold">
      {{ hasError ? 'Platební QR kód nelze vytvořit' : 'Platební QR kód – upozornění' }}
    </div>
    <ul class="m-0 pl-4 text-sm">
      <li v-for="issue in issues" :key="issue.code" :data-test="`payment-qr-issue-${issue.code}`">
        {{ issue.message }}
      </li>
    </ul>
  </q-banner>
</template>

<script setup lang="ts">
import type { PaymentQrIssueSchema } from '@/client'
import { computed } from 'vue'

const props = defineProps<{ issues: PaymentQrIssueSchema[] }>()

const hasError = computed(() => props.issues.some((issue) => issue.severity === 'error'))
</script>
