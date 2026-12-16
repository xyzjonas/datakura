<template>
  <div class="flex flex-wrap items-start justify-between gap-3">
    <div class="flex flex-col gap-1 min-w-0">
      <h1 class="text-2xl font-bold" data-test="customer-name">{{ customer.name }}</h1>
      <div class="flex flex-wrap items-center gap-2 text-gray-5">
        <span class="flex items-center">
          <CopyToClipBoardButton :text="customer.code" />
          <small class="mr-1">Kód:</small>
          <span data-test="customer-code">{{ customer.code }}</span>
        </span>
        <q-badge v-if="customer.is_self" color="positive" class="rounded-sm">Naše firma</q-badge>
        <q-badge v-if="!customer.is_valid" color="negative" class="rounded-sm">Neaktivní</q-badge>
        <q-badge v-if="customer.is_deleted" color="grey-8" class="rounded-sm">Smazaný</q-badge>
      </div>
    </div>
    <div class="flex flex-wrap items-center gap-2">
      <q-btn
        outline
        color="primary"
        icon="sym_o_bolt"
        label="Rychlá objednávka"
        :loading="quickSell.loading.value"
        data-test="quick-order-btn"
        @click="quickSell.start(customer.code)"
      />
      <q-btn
        unelevated
        color="primary"
        icon="edit"
        label="Upravit"
        data-test="edit-btn"
        @click="emit('edit')"
      />
    </div>
    <div
      v-if="quickSell.error.value"
      role="alert"
      class="w-full rounded bg-red-1 text-negative p-3 font-bold"
      data-test="quick-sell-error"
    >
      {{ quickSell.error.value }}
    </div>
  </div>
</template>

<script setup lang="ts">
import type { CustomerSchema } from '@/client'
import CopyToClipBoardButton from '@/components/CopyToClipBoardButton.vue'
import { useQuickSell } from '@/composables/use-quick-sell'

defineProps<{ customer: CustomerSchema }>()
const quickSell = useQuickSell()
const emit = defineEmits<{ (e: 'edit'): void }>()
</script>
