<template>
  <ForegroundPanel no-padding data-test="quick-facts">
    <div class="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-5">
      <div
        v-for="fact in facts"
        :key="fact.key"
        class="flex items-center gap-3 p-4 min-w-0 border-r last:border-r-0 dark:border-dark-3"
      >
        <div
          class="size-10 shrink-0 rounded flex items-center justify-center bg-primary/10 text-primary"
        >
          <q-icon :name="fact.icon" size="sm" />
        </div>
        <div class="flex flex-col min-w-0">
          <span class="text-xs text-muted">{{ fact.label }}</span>
          <strong class="text-lg truncate" :data-test="`fact-${fact.key}`">{{ fact.value }}</strong>
        </div>
      </div>
    </div>
  </ForegroundPanel>
</template>

<script setup lang="ts">
import type { CustomerSchema } from '@/client'
import { customerTypeLabel } from '@/components/customer/customer-flags'
import ForegroundPanel from '@/components/ForegroundPanel.vue'
import ForegroundPanel from '@/components/ForegroundPanel.vue'
import { countryFlag, countryName } from '@/utils/countries'
import { computed } from 'vue'

const props = defineProps<{ customer: CustomerSchema }>()

const facts = computed(() => {
  const c = props.customer
  return [
    {
      key: 'discount',
      icon: 'sym_o_percent',
      label: 'Slevová skupina',
      value: c.discount_group?.name ?? 'Bez slevy',
    },
    {
      key: 'role',
      icon: 'sym_o_swap_horiz',
      label: 'Role',
      value: c.is_supplier ? 'Dodavatel' : 'Odběratel',
    },
    {
      key: 'payment',
      icon: 'sym_o_payments',
      label: 'Výchozí platba',
      value: c.default_payment_method?.name || '—',
    },
    {
      key: 'type',
      icon: 'sym_o_apartment',
      label: 'Typ',
      value: customerTypeLabel(c.customer_type) || '—',
    },
    {
      key: 'country',
      icon: 'sym_o_public',
      icon: 'sym_o_public',
      label: 'Země',
      value: c.state ? `${countryFlag(c.state)} ${countryName(c.state)}`.trim() : '—',
    },
  ]
})
</script>
