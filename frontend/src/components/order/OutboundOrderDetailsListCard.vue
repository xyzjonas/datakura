<template>
  <ForegroundPanel class="flex flex-col">
    <template #header>
      <span class="text-xs text-muted">INFORMACE O DOKLADU</span>
    </template>
    <q-list dense class="mt-2" separator>
      <q-item clickable>
        <q-item-section>Číslo dokladu</q-item-section>
        <q-item-section avatar>
          <span class="flex gap-1 font-bold">
            {{ order.code }}
            <CopyToClipBoardButton v-if="order.code" :text="order.code" />
          </span>
        </q-item-section>
      </q-item>
      <q-item clickable>
        <q-item-section>Číslo objednávky zákazníka</q-item-section>
        <q-item-section avatar>
          <span class="flex gap-1 items-center">
            <span :class="order.duplicate_external_codes?.length ? 'text-negative' : ''">{{
              order.external_code
            }}</span>
            <DuplicateCodeBadge :codes="order.duplicate_external_codes" />
            <CopyToClipBoardButton v-if="order.external_code" :text="order.external_code" />
          </span>
        </q-item-section>
      </q-item>
      <q-item clickable>
        <q-item-section>Popis</q-item-section>
        <q-item-section avatar>{{ order.description }}</q-item-section>
      </q-item>
      <q-item clickable>
        <q-item-section>Měna objednávky</q-item-section>
        <q-item-section avatar data-test="order-currency">{{
          order.document_currency
        }}</q-item-section>
      </q-item>
      <q-item v-if="order.document_currency !== order.currency" clickable>
        <q-item-section
          >Kurz (1 {{ order.document_currency }} v {{ order.currency }})</q-item-section
        >
        <q-item-section avatar data-test="order-exchange-rate">{{
          order.exchange_rate
        }}</q-item-section>
      </q-item>

      <q-item clickable>
        <q-item-section>Požadovaný termín dodání</q-item-section>
        <q-item-section avatar>{{ formatDateLong(order.requested_delivery_date) }}</q-item-section>
      </q-item>
      <q-item v-if="'expedition_date' in order" clickable>
        <q-item-section>
          {{ order.expedition_date_actual ? 'Datum expedice' : 'Plánovaná expedice' }}
        </q-item-section>
        <q-item-section avatar>
          <ExpeditionDate :date="order.expedition_date" :actual="order.expedition_date_actual" />
        </q-item-section>
      </q-item>
      <template v-if="'fulfilled_date' in order">
        <q-item clickable>
          <q-item-section>Objednávka splněna</q-item-section>
          <q-item-section avatar>{{ formatDateLong(order.fulfilled_date) }}</q-item-section>
        </q-item>
        <q-item clickable>
          <q-item-section>Datum zrušení</q-item-section>
          <q-item-section avatar>{{ formatDateLong(order.cancelled_date) }}</q-item-section>
        </q-item>
      </template>
    </q-list>
  </ForegroundPanel>
</template>

<script setup lang="ts">
import DuplicateCodeBadge from './DuplicateCodeBadge.vue'
import ExpeditionDate from './ExpeditionDate.vue'
import type { OutboundDocument } from '@/composables/use-outbound-document-api'
import ForegroundPanel from '../ForegroundPanel.vue'
import { formatDateLong } from '@/utils/date'
import CopyToClipBoardButton from '../CopyToClipBoardButton.vue'

defineProps<{ order: OutboundDocument }>()
</script>

<style lang="scss" scoped></style>
