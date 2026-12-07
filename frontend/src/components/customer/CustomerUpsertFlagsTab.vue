<template>
  <div class="flex flex-col gap-4">
    <ToggleRow
      v-for="flag in CUSTOMER_FLAGS"
      :key="flag.key"
      v-model="form[flag.key]"
      :data-test="flag.dataTest"
      :label="flag.label"
      :description="flag.description"
    />
  </div>
</template>

<script setup lang="ts">
import type { CustomerCreateOrUpdateSchema } from '@/client'
import { CUSTOMER_FLAGS } from '@/components/customer/customer-flags'
import ToggleRow from '@/components/customer/ToggleRow.vue'

const form = defineModel<CustomerCreateOrUpdateSchema>({ required: true })
</script>
