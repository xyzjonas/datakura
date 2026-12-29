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
      <q-input
        v-model.trim="form.identification"
        data-test="ico-input"
        outlined
        label="IČ"
        @keydown.enter.prevent="loadFromAres"
      >
        <template #append>
          <q-btn
            flat
            dense
            round
            icon="cloud_download"
            data-test="ares-btn"
            :loading="aresLoading"
            :disable="!canLoadFromAres"
            @click="loadFromAres"
          >
            <q-tooltip>Načíst z ARES</q-tooltip>
          </q-btn>
        </template>
      </q-input>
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
import { computed, ref } from 'vue'
import {
  warehouseApiRoutesCustomerGetAresCompany,
  type CustomerCreateOrUpdateSchema,
} from '@/client'
import { useApi } from '@/composables/use-api'
import CountrySelect from '@/components/selects/CountrySelect.vue'
import { rules } from '@/utils/rules'

const form = defineModel<CustomerCreateOrUpdateSchema>({ required: true })

const { onResponse } = useApi()

const aresLoading = ref(false)
const canLoadFromAres = computed(() =>
  /^\d{1,8}$/.test((form.value.identification ?? '').replace(/\s/g, '')),
)

const loadFromAres = async () => {
  if (!canLoadFromAres.value || aresLoading.value) return
  aresLoading.value = true
  try {
    const result = await warehouseApiRoutesCustomerGetAresCompany({
      path: { ico: form.value.identification!.replace(/\s/g, '') },
    })
    const company = onResponse(result)?.data
    if (!company) return
    // only what ARES delivers; code, type, terms and flags stay untouched
    const patch: Partial<CustomerCreateOrUpdateSchema> = {
      name: company.name,
      identification: company.identification,
      tax_identification: company.tax_identification,
      street: company.street,
      city: company.city,
      postal_code: company.postal_code,
      state: company.state,
    }
    for (const [key, value] of Object.entries(patch)) {
      if (value) (form.value as Record<string, unknown>)[key] = value
    }
  } finally {
    aresLoading.value = false
  }
}

const customerTypeOptions = [
  { label: 'Firma', value: 'FIRMA' },
  { label: 'Osoba', value: 'OSOBA' },
]
</script>
