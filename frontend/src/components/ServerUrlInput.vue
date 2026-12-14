<template>
  <q-input
    v-model="model"
    outlined
    label="Server"
    hint="Adresa serveru, např. http://10.0.0.35:8080"
    type="url"
    inputmode="url"
    autocapitalize="off"
    :rules="[rules.notEmpty, validUrl]"
    data-test="server-url-input"
  />
</template>

<script setup lang="ts">
import { normalizeBaseUrl } from '@/utils/api-base-url'
import { rules } from '@/utils/rules'

const model = defineModel<string>({ required: true })

const validUrl = (value: string) => normalizeBaseUrl(value) !== null || 'Neplatná adresa serveru'
</script>
