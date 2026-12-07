<template>
  <q-dialog v-model="showDialog" position="bottom">
    <q-card class="w-full">
      <div class="p-4">
        <div class="w-full flex items-center mb-4 gap-2">
          <span class="text-2xl uppercase">{{ title }}</span>
          <q-btn flat round icon="close" v-close-popup class="ml-auto" />
        </div>

        <q-form class="grid grid-cols-1 md:grid-cols-2 gap-3" @submit="onSubmit">
          <q-input v-model.trim="form.name" outlined label="Název" :rules="[rules.notEmpty]" />
          <q-select
            v-model="form.currency"
            outlined
            label="Měna"
            :options="currencyOptions"
            emit-value
          />
          <q-input v-model.trim="form.account_number" outlined label="Číslo účtu" />
          <q-input v-model.trim="form.bank_code" outlined label="Kód banky" />
          <q-input
            v-model.trim="form.iban"
            outlined
            label="IBAN"
            hint="Potřebný pro QR platbu"
            data-test="bank-account-iban"
          />
          <q-input v-model.trim="form.swift" outlined label="SWIFT/BIC" />
          <q-input v-model.trim="form.bank_name" outlined label="Banka" />
          <q-input v-model="form.note" outlined label="Poznámka" />

          <div class="mt-2 flex justify-end md:col-span-2">
            <q-btn
              type="submit"
              unelevated
              color="primary"
              :loading="loading"
              :label="submitLabel"
              class="h-[3rem] min-w-[10rem]"
            />
          </div>
        </q-form>
      </div>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import type { BankAccountCreateOrUpdateSchema } from '@/client'
import { useCurrencySettings } from '@/composables/use-currency-settings'
import { rules } from '@/utils/rules'
import { computed } from 'vue'

const showDialog = defineModel<boolean>('show', { default: false })
const form = defineModel<BankAccountCreateOrUpdateSchema>({ required: true })

withDefaults(
  defineProps<{
    title?: string
    submitLabel?: string
    loading?: boolean
  }>(),
  {
    title: 'Bankovní účet',
    submitLabel: 'uložit',
    loading: false,
  },
)

const emit = defineEmits<{
  (e: 'submit', body: BankAccountCreateOrUpdateSchema): void
}>()

const { currencies } = useCurrencySettings()
const currencyOptions = computed(() => currencies.value)

const onSubmit = () => {
  emit('submit', { ...form.value })
}
</script>
