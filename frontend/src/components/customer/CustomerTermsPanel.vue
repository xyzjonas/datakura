<template>
  <CustomerPanel title="Obchodní podmínky" test-id="terms" @edit="emit('edit')">
    <div class="flex flex-col gap-1">
      <CustomerInfoRow label="Cenový typ" :value="customer.price_type" />
      <CustomerInfoRow label="Slevová skupina" :value="discountGroupLabel" />
      <CustomerInfoRow label="Skupina" :value="customer.group?.name" />
    </div>
    <div class="flex flex-col gap-1 border-t pt-3 dark:border-dark-3">
      <CustomerInfoRow label="Splatnost (dny)" :value="customer.invoice_due_days" />
      <CustomerInfoRow label="Blokovat po dnech" :value="customer.block_after_due_days" />
      <CustomerInfoRow
        label="Výchozí platební metoda"
        :value="customer.default_payment_method?.name"
      />
      <CustomerInfoRow label="Výchozí typ dopravy" :value="customer.default_shipping_type?.name" />
    </div>
    <div class="flex flex-col gap-1 border-t pt-3 dark:border-dark-3">
      <CustomerInfoRow label="Měna zákazníka" :value="customer.currency" />
      <CustomerInfoRow label="Vlastní minimální hodnota" :value="customer.minimum_item_value" />
      <CustomerInfoRow label="Poznámka" :value="customer.note" />
    </div>
  </CustomerPanel>
</template>

<script setup lang="ts">
import type { CustomerSchema } from '@/client'
import CustomerInfoRow from '@/components/customer/CustomerInfoRow.vue'
import CustomerPanel from '@/components/customer/CustomerPanel.vue'
import { computed } from 'vue'

const props = defineProps<{ customer: CustomerSchema }>()
const emit = defineEmits<{ (e: 'edit'): void }>()

const discountGroupLabel = computed(() => {
  const group = props.customer.discount_group
  return group ? `${group.name} (${group.discount_percent} %)` : 'Bez slevy'
})
</script>
