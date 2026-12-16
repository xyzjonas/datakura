<template>
  <q-select
    v-model="model"
    outlined
    dense
    emit-value
    map-options
    :label="label"
    :options="options"
    :loading="loading"
    hide-bottom-space
    data-test="email-account-select"
  />
</template>

<script setup lang="ts">
import { useEmailAccounts } from '@/composables/use-email-accounts'
import { computed, onMounted } from 'vue'

const model = defineModel<number | null>({ required: true })
const props = withDefaults(
  defineProps<{
    label?: string
    // adds a "default account" entry (value null) - for templates, which may have none
    allowDefault?: boolean
  }>(),
  { label: 'Odesílací účet', allowDefault: false },
)

const { accounts, loading, reload } = useEmailAccounts()
onMounted(reload)

const describe = (name: string, address: string) => (address ? `${name} (${address})` : name)

const options = computed(() => {
  const entries = accounts.value.map((account) => ({
    label: describe(account.name, account.from_email),
    value: account.id,
  }))
  if (!props.allowDefault) return entries
  const standard = accounts.value.find((account) => account.is_default)
  return [
    { label: standard ? `Výchozí účet - ${standard.name}` : 'Výchozí účet', value: null },
    ...entries,
  ]
})
</script>
