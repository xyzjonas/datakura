<template>
  <ForegroundPanel class="flex flex-col">
    <template #header>
      <span class="text-xs text-muted">INFORMACE O DOKLADU</span>
    </template>
    <q-list dense class="mt-2" separator>
      <q-item clickable>
        <q-item-section>Číslo dokladu</q-item-section>
        <q-item-section avatar>
          <span class="flex gap-1 font-bold" data-test="invoice-code">
            {{ invoice.code }}
            <CopyToClipBoardButton v-if="invoice.code" :text="invoice.code" />
          </span>
        </q-item-section>
      </q-item>
      <q-item clickable>
        <q-item-section>Datum vystavení</q-item-section>
        <q-item-section avatar data-test="invoice-issued-date">{{
          invoice.issued_date ?? '-'
        }}</q-item-section>
      </q-item>
      <q-item clickable>
        <q-item-section>Splatnost</q-item-section>
        <q-item-section avatar data-test="invoice-due-date">{{
          invoice.due_date ?? '-'
        }}</q-item-section>
      </q-item>
      <q-item clickable>
        <q-item-section>DUZP</q-item-section>
        <q-item-section avatar data-test="invoice-taxable-supply-date">{{
          invoice.taxable_supply_date ?? '-'
        }}</q-item-section>
      </q-item>
      <q-item clickable>
        <q-item-section>Platební metoda</q-item-section>
        <q-item-section avatar data-test="invoice-payment-method">{{
          invoice.payment_method?.name ?? '-'
        }}</q-item-section>
      </q-item>
      <q-item v-if="invoice.effective_bank_account" clickable>
        <q-item-section>Bankovní účet</q-item-section>
        <q-item-section avatar data-test="invoice-bank-account">{{
          bankAccountLabel
        }}</q-item-section>
      </q-item>
      <q-item clickable>
        <q-item-section>Měna</q-item-section>
        <q-item-section avatar data-test="invoice-currency">{{ invoice.currency }}</q-item-section>
      </q-item>
      <q-item v-if="invoice.external_code" clickable>
        <q-item-section>Číslo objednávky zákazníka</q-item-section>
        <q-item-section avatar>
          <span class="flex gap-1" data-test="invoice-external-code">
            {{ invoice.external_code }}
            <CopyToClipBoardButton :text="invoice.external_code" />
          </span>
        </q-item-section>
      </q-item>
      <q-item v-if="invoice.paid_date" clickable>
        <q-item-section>Uhrazeno</q-item-section>
        <q-item-section avatar data-test="invoice-paid-date">{{
          invoice.paid_date
        }}</q-item-section>
      </q-item>
      <q-item clickable>
        <q-item-section>Počet objednávek</q-item-section>
        <q-item-section avatar data-test="invoice-order-count">{{ orderCount }}</q-item-section>
      </q-item>
      <q-item clickable>
        <q-item-section>Celkem</q-item-section>
        <q-item-section avatar>
          <span class="font-bold text-primary" data-test="invoice-total">
            {{ total.toFixed(2) }} {{ invoice.currency }}
          </span>
        </q-item-section>
      </q-item>
    </q-list>
  </ForegroundPanel>
</template>

<script setup lang="ts">
import type { InvoiceDetailSchema } from '@/client'
import CopyToClipBoardButton from '@/components/CopyToClipBoardButton.vue'
import ForegroundPanel from '@/components/ForegroundPanel.vue'
import {
  getInvoiceDetailOrders,
  getInvoiceDetailTotal,
  type InvoiceDetailLike,
} from '@/views/invoice-detail'
import { computed } from 'vue'

const props = defineProps<{ invoice: InvoiceDetailSchema & InvoiceDetailLike }>()

const orderCount = computed(() => getInvoiceDetailOrders(props.invoice).length)
const total = computed(() => getInvoiceDetailTotal(props.invoice))
const bankAccountLabel = computed(() => {
  const account = props.invoice.effective_bank_account
  if (!account) {
    return '-'
  }
  const number = account.account_number
    ? `${account.account_number}${account.bank_code ? '/' + account.bank_code : ''}`
    : account.iban
  return number ? `${account.name} (${number})` : account.name
})
</script>
