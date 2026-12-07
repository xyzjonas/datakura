<template>
  <q-select
    v-model="modelValue"
    outlined
    clearable
    clear-icon="sym_o_close_small"
    emit-value
    map-options
    :options="options"
    option-label="label"
    option-value="value"
    :label="label"
    :hint="hint"
    data-test="bank-account-select"
  >
    <template #no-option>
      <q-item>
        <q-item-section class="text-grey">Žádné bankovní účty</q-item-section>
      </q-item>
    </template>
  </q-select>
</template>

<script setup lang="ts">
import { warehouseApiRoutesBankAccountsGetBankAccounts, type BankAccountSchema } from '@/client'
import { onMounted, ref } from 'vue'

const modelValue = defineModel<number | null | undefined>()

withDefaults(
  defineProps<{
    label?: string
    hint?: string
  }>(),
  {
    label: 'Bankovní účet',
    hint: undefined,
  },
)

type SelectOption = { label: string; value: number }

const options = ref<SelectOption[]>([])

const toOption = (account: BankAccountSchema): SelectOption => ({
  label: `${account.name} (${account.currency})`,
  value: account.id,
})

onMounted(async () => {
  const result = await warehouseApiRoutesBankAccountsGetBankAccounts({
    query: { page: 1, page_size: 100 },
  })
  if (!result.error) {
    options.value = (result.data?.data ?? []).map(toOption)
  }
})
</script>
