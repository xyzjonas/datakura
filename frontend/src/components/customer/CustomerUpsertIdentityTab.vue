<template>
  <div class="flex flex-col gap-3">
    <div class="grid grid-cols-2 gap-2">
      <q-input v-model.trim="form.code" outlined label="Kód" :rules="[rules.notEmpty]" />
      <q-input v-model.trim="form.name" outlined label="Název" :rules="[rules.notEmpty]" />
      <q-select
        v-model="form.customer_type"
        :options="customerTypeOptions"
        option-label="label"
        option-value="value"
        emit-value
        map-options
        outlined
        label="Typ"
        :rules="[rules.notEmpty]"
      />
    </div>
    <div class="grid grid-cols-2 gap-2">
      <q-input v-model.trim="form.identification" outlined label="IČ" />
      <q-input v-model.trim="form.tax_identification" outlined label="DIČ" />
    </div>
    <div class="grid grid-cols-2 gap-2">
      <q-input v-model.trim="form.street" outlined label="Ulice" class="col-span-2" />
      <q-input v-model.trim="form.city" outlined label="Město" />
      <q-input v-model.trim="form.postal_code" outlined label="PSČ" />
      <CountrySelect
        v-model="form.state"
        label="Země sídla"
        hint="U dodavatele výchozí země původu zboží"
        :rules="[rules.notEmpty]"
      />
    </div>
    <div class="grid grid-cols-2 gap-2">
      <q-input v-model.trim="form.email" outlined label="Email" type="email" />
      <q-input v-model.trim="form.phone" outlined label="Telefon" />
      <q-input
        v-model.trim="form.invoice_emails"
        data-test="invoice-emails"
        outlined
        label="Fakturační e-mail"
        hint="Více adres oddělte čárkou"
        class="col-span-2"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import type { CustomerCreateOrUpdateSchema } from '@/client'
import CountrySelect from '@/components/selects/CountrySelect.vue'
import { rules } from '@/utils/rules'

const form = defineModel<CustomerCreateOrUpdateSchema>({ required: true })

const customerTypeOptions = [
  { label: 'Firma', value: 'FIRMA' },
  { label: 'Osoba', value: 'OSOBA' },
]
</script>
