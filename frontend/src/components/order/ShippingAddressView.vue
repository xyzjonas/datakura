<template>
  <div class="flex flex-col gap-0.5 text-sm">
    <span v-if="label" class="text-xs text-muted uppercase">{{ label }}</span>
    <strong class="text-base">{{ address.name || '—' }}</strong>
    <span>{{ address.street }}</span>
    <span>{{ [address.postal_code, address.city].filter(Boolean).join(' ') }}</span>
    <span class="text-muted">{{ address.state }}</span>
    <span v-if="address.email" class="flex items-center gap-1 mt-1">
      <q-icon name="sym_o_mail" size="16px" class="text-muted" />{{ address.email }}
    </span>
    <span v-if="address.phone" class="flex items-center gap-1">
      <q-icon name="sym_o_call" size="16px" class="text-muted" />{{ address.phone }}
    </span>
  </div>
</template>

<script setup lang="ts">
import type { ShippingAddress } from '@/utils/shipping-form'

defineProps<{
  address: ShippingAddress
  label?: string
}>()
</script>
