<template>
  <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
    <q-input v-model.trim="address.name" outlined label="Jméno / Název" />
    <q-select v-model="address.state" outlined label="Stát" :options="SHIPPING_STATES" emit-value />
    <q-input v-model.trim="address.street" outlined label="Ulice" />
    <q-input v-model.trim="address.city" outlined label="Město" />
    <q-input v-model.trim="address.postal_code" outlined label="PSČ" />
    <q-input v-model.trim="address.email" outlined type="email" label="Email" />
    <q-input v-model.trim="address.phone" outlined label="Telefon" />
  </div>
</template>

<script setup lang="ts">
import { SHIPPING_STATES, type ShippingAddress } from '@/utils/shipping-form'

const address = defineModel<ShippingAddress>({ required: true })
</script>
