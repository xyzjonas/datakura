<template>
  <q-dialog v-model="show">
    <q-card class="w-full max-w-sm" data-test="quick-sell-offer">
      <q-card-section class="flex flex-col gap-3">
        <div>
          <div class="text-xs text-muted">ZÁKAZNÍK</div>
          <div class="text-xl font-bold break-words">{{ customer.title ?? customer.code }}</div>
        </div>
        <QuickSellButton :customer-code="customer.code" />
        <q-btn
          outline
          no-caps
          color="primary"
          label="Otevřít zákazníka"
          class="touch-btn"
          data-test="quick-sell-open-customer"
          :to="{ name: 'customerDetail', params: { customerCode: customer.code } }"
          @click="show = false"
        />
      </q-card-section>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import type { CodeMatchSchema } from '@/client'
import QuickSellButton from './QuickSellButton.vue'

/** A scanned customer code: offer a quick sale ("rychlá objednávka") besides opening them. */
const show = defineModel<boolean>({ required: true })
defineProps<{ customer: CodeMatchSchema }>()
</script>
