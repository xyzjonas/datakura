<template>
  <CustomerPanel title="Základní údaje a adresa" test-id="identity" @edit="emit('edit')">
    <div class="flex flex-col gap-1">
      <CustomerInfoRow label="IČ" :value="customer.identification" />
      <CustomerInfoRow label="DIČ" :value="customer.tax_identification" />
      <CustomerInfoRow label="Typ" :value="customerTypeLabel(customer.customer_type)" />
    </div>
    <div class="flex flex-col gap-1 border-t pt-3 dark:border-dark-3">
      <CustomerInfoRow label="Ulice" :value="customer.street" />
      <CustomerInfoRow label="Město" :value="customer.city" />
      <CustomerInfoRow label="PSČ" :value="customer.postal_code" />
      <CustomerInfoRow label="Země sídla">
        {{ countryFlag(customer.state) }} {{ countryName(customer.state) || '—' }}
      </CustomerInfoRow>
    </div>
    <div class="flex flex-col gap-1 border-t pt-3 dark:border-dark-3">
      <CustomerInfoRow label="E-mail">
        <a
          v-if="customer.email"
          :href="`mailto:${customer.email}`"
          class="text-primary hover:underline"
        >
          {{ customer.email }}
        </a>
      </CustomerInfoRow>
      <CustomerInfoRow label="Telefon">
        <a
          v-if="customer.phone"
          :href="`tel:${customer.phone}`"
          class="text-primary hover:underline"
        >
          {{ customer.phone }}
        </a>
      </CustomerInfoRow>
      <CustomerInfoRow label="Fakturační e-mail">
        <span
          v-if="invoiceEmails.length"
          class="flex flex-col items-end"
          data-test="invoice-emails"
        >
          <a
            v-for="mail in invoiceEmails"
            :key="mail"
            :href="`mailto:${mail}`"
            class="text-primary hover:underline"
          >
            {{ mail }}
          </a>
        </span>
      </CustomerInfoRow>
    </div>
  </CustomerPanel>
</template>

<script setup lang="ts">
import type { CustomerSchema } from '@/client'
import CustomerInfoRow from '@/components/customer/CustomerInfoRow.vue'
import CustomerPanel from '@/components/customer/CustomerPanel.vue'
import { customerTypeLabel } from '@/components/customer/customer-flags'
import { countryFlag, countryName } from '@/utils/countries'
import { computed } from 'vue'

const props = defineProps<{ customer: CustomerSchema }>()
const emit = defineEmits<{ (e: 'edit'): void }>()

const invoiceEmails = computed(() =>
  (props.customer.invoice_emails ?? '')
    .split(',')
    .map((mail) => mail.trim())
    .filter(Boolean),
)
</script>
