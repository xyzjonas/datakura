<template>
  <div
    class="grid grid-cols-2 md:grid-cols-5 gap-3 border-t pt-3 dark:border-dark-3"
    data-test="quick-facts"
  >
    <div v-for="fact in facts" :key="fact.label" class="flex flex-col min-w-0">
      <span class="text-xs text-muted uppercase">{{ fact.label }}</span>
      <span class="font-medium truncate" :data-test="`fact-${fact.key}`">{{ fact.value }}</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import type { CustomerSchema } from '@/client'
import { customerTypeLabel } from '@/components/customer/customer-flags'
import { countryFlag, countryName } from '@/utils/countries'
import { computed } from 'vue'

const props = defineProps<{ customer: CustomerSchema }>()

const facts = computed(() => {
  const c = props.customer
  return [
    { key: 'discount', label: 'Slevová skupina', value: c.discount_group?.name ?? 'Bez slevy' },
    { key: 'role', label: 'Role', value: c.is_supplier ? 'Dodavatel' : 'Odběratel' },
    { key: 'payment', label: 'Výchozí platba', value: c.default_payment_method?.name || '—' },
    { key: 'type', label: 'Typ', value: customerTypeLabel(c.customer_type) || '—' },
    {
      key: 'country',
      label: 'Země',
      value: c.state ? `${countryFlag(c.state)} ${countryName(c.state)}`.trim() : '—',
    },
  ]
})
</script>
