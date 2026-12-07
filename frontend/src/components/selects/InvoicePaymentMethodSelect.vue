<template>
  <q-select
    v-model="modelValue"
    outlined
    use-input
    fill-input
    clearable
    clear-icon="sym_o_close_small"
    hide-dropdown-icon
    emit-value
    map-options
    :options="options"
    option-label="label"
    option-value="value"
    :label="label"
    :hint="hint"
    input-debounce="250"
    hide-selected
    @filter="onFilter"
  >
    <template #no-option>
      <q-item>
        <q-item-section class="text-grey">Žádné platební metody</q-item-section>
      </q-item>
    </template>
  </q-select>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesInvoicePaymentMethodsGetInvoicePaymentMethods,
  type InvoicePaymentMethodSchema,
} from '@/client'
import { ref, watch } from 'vue'

const modelValue = defineModel<string | null | undefined>()

const emit = defineEmits<{
  (e: 'change', method: InvoicePaymentMethodSchema | null): void
}>()

withDefaults(
  defineProps<{
    label?: string
    hint?: string
  }>(),
  {
    label: 'Platební metoda',
    hint: 'Způsob platby faktury (např. převod, hotově, kartou)',
  },
)

type SelectOption = {
  label: string
  value: string
}

const options = ref<SelectOption[]>([])
const known = new Map<string, InvoicePaymentMethodSchema>()

// only user-driven changes are announced, not the initial prefill
watch(modelValue, (name) => emit('change', (name && known.get(name)) || null))

const toOptions = (items: InvoicePaymentMethodSchema[]): SelectOption[] => {
  items.forEach((item) => known.set(item.name, item))
  return items.map((item) => ({
    label: item.name,
    value: item.name,
  }))
}

const fetchPaymentMethods = async (searchTerm?: string) => {
  const result = await warehouseApiRoutesInvoicePaymentMethodsGetInvoicePaymentMethods({
    query: {
      page: 1,
      page_size: 20,
      search_term: searchTerm,
    },
  })

  if (result.error) {
    return
  }

  options.value = toOptions(result.data?.data ?? [])
}

const onFilter = async (
  val: string,
  update: (callbackFn: () => void) => void,
  abort: () => void,
) => {
  const term = val.trim()

  if (!term) {
    await fetchPaymentMethods()
    update(() => {
      options.value = [...options.value]
    })
    return
  }

  await fetchPaymentMethods(term)
  if (!options.value.length) {
    abort()
    return
  }

  update(() => {
    options.value = [...options.value]
  })
}

await fetchPaymentMethods()
</script>
