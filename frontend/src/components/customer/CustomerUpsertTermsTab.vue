<template>
  <div class="flex flex-col gap-3">
    <div class="grid grid-cols-2 gap-2">
      <q-select
        v-model="form.price_type"
        :options="priceTypeOptions"
        option-label="label"
        option-value="value"
        emit-value
        map-options
        outlined
        label="Cenový typ"
        :rules="[rules.notEmpty]"
      />
      <DiscountGroupSelect v-model="form.discount_group_code" />
      <q-input
        v-model.number="form.invoice_due_days"
        outlined
        label="Splatnost (dny)"
        type="number"
      />
      <q-input
        v-model.number="form.block_after_due_days"
        outlined
        label="Blokovat po dnech"
        type="number"
      />
      <InvoicePaymentMethodSelect
        v-model="form.default_payment_method_name"
        label="Výchozí platební metoda"
        hint="Použije se jako předvyplněná metoda při tvorbě faktury."
      />
      <CustomerDefaultShippingTypeSelect v-model="form.default_shipping_type_id" />
      <q-select
        v-model="form.customer_group_code"
        :options="customerGroups"
        option-label="name"
        option-value="code"
        emit-value
        map-options
        outlined
        label="Skupina"
        :rules="[rules.notEmpty]"
      />
    </div>
    <CustomerMinimumValueFields
      v-model:minimum-item-value="form.minimum_item_value"
      v-model:enabled="form.minimum_item_value_enabled"
    />
    <CustomerCurrencySelect v-model="form.currency" />
    <q-input v-model.trim="form.note" outlined type="textarea" rows="3" label="Poznámka" />
  </div>
</template>

<script setup lang="ts">
import type { CustomerCreateOrUpdateSchema, CustomerGroupSchema } from '@/client'
import CustomerCurrencySelect from '@/components/customer/CustomerCurrencySelect.vue'
import CustomerDefaultShippingTypeSelect from '@/components/customer/CustomerDefaultShippingTypeSelect.vue'
import CustomerMinimumValueFields from '@/components/customer/CustomerMinimumValueFields.vue'
import DiscountGroupSelect from '@/components/selects/DiscountGroupSelect.vue'
import InvoicePaymentMethodSelect from '@/components/selects/InvoicePaymentMethodSelect.vue'
import { rules } from '@/utils/rules'

const form = defineModel<CustomerCreateOrUpdateSchema>({ required: true })

defineProps<{ customerGroups?: CustomerGroupSchema[] }>()

const priceTypeOptions = [{ label: 'Firmy', value: 'FIRMY' }]
</script>
