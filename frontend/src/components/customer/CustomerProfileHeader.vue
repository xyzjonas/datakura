<template>
  <ForegroundPanel class="flex flex-col gap-3">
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
          icon="sym_o_label"
          label="Štítek"
          disable
          data-test="label-btn"
        />
        <q-btn
          outline
          color="primary"
          icon="sym_o_order_play"
          label="Rychlá objednávka"
          disable
          data-test="quick-order-btn"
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
    </div>
    <CustomerQuickFacts :customer="customer" />
  </ForegroundPanel>
</template>

<script setup lang="ts">
import type { CustomerSchema } from '@/client'
import CopyToClipBoardButton from '@/components/CopyToClipBoardButton.vue'
import CustomerQuickFacts from '@/components/customer/CustomerQuickFacts.vue'
import ForegroundPanel from '@/components/ForegroundPanel.vue'

defineProps<{ customer: CustomerSchema }>()
const emit = defineEmits<{ (e: 'edit'): void }>()
</script>
