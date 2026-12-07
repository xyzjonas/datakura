<template>
  <CustomerPanel title="Nastavení a příznaky" test-id="flags" @edit="emit('edit')">
    <div class="flex flex-col gap-1">
      <q-toggle
        v-for="flag in CUSTOMER_FLAGS"
        :key="flag.key"
        :model-value="customer[flag.key]"
        :label="flag.label"
        :disable="pending.has(flag.key)"
        :data-test="`flag-${flag.key}`"
        dense
        class="text-sm"
        @update:model-value="(value) => toggle(flag.key, value)"
      />
    </div>
  </CustomerPanel>
</template>

<script setup lang="ts">
import { warehouseApiRoutesCustomerPatchCustomerFlags } from '@/client'
import type { CustomerSchema } from '@/client'
import CustomerPanel from '@/components/customer/CustomerPanel.vue'
import { CUSTOMER_FLAGS, type CustomerFlagKey } from '@/components/customer/customer-flags'
import { useApi } from '@/composables/use-api'
import { reactive } from 'vue'

const customer = defineModel<CustomerSchema>({ required: true })
const emit = defineEmits<{ (e: 'edit'): void }>()

const { onResponse } = useApi()
const pending = reactive(new Set<CustomerFlagKey>())

/** Saves the flag right away; the toggle stays on the stored value unless the PATCH succeeds. */
const toggle = async (key: CustomerFlagKey, value: boolean) => {
  pending.add(key)
  try {
    const result = await warehouseApiRoutesCustomerPatchCustomerFlags({
      path: { customer_code: customer.value.code },
      body: { [key]: value },
    })
    const response = onResponse(result)
    if (response?.data) customer.value = response.data
  } finally {
    pending.delete(key)
  }
}
</script>
