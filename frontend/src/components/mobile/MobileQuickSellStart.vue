<template>
  <div class="flex flex-col gap-3" data-test="quick-sell-start-page">
    <ScanInput
      v-model:error="error"
      :loading="loading || searching"
      label="Zákazník (kód nebo jméno)"
      @scan="onScan"
    />
  </div>
</template>

<script setup lang="ts">
import { warehouseApiRoutesCustomerGetCustomers } from '@/client'
import { useQuickSell } from '@/composables/use-quick-sell'
import { computed, ref } from 'vue'
import ScanInput from './ScanInput.vue'

/**
 * Handheld entry of a quick sale: scan (or type) a customer code or name and the quick
 * sale starts right away, exactly as with the customer's "Rychlá objednávka" button.
 */
const { loading, error: quickSellError, start } = useQuickSell()

const lookupError = ref<string | null>(null)
const searching = ref(false)
const error = computed({
  get: () => lookupError.value ?? quickSellError.value,
  set: (value: string | null) => {
    lookupError.value = value
    quickSellError.value = value
  },
})

const NOT_FOUND = 'Zákazník nebyl nalezen'
const AMBIGUOUS = 'Nalezeno více zákazníků, zadejte přesnější kód nebo jméno'
const LOOKUP_FAILED = 'Vyhledání zákazníka se nezdařilo'

const resolveCustomerCode = async (term: string): Promise<string | null> => {
  const response = await warehouseApiRoutesCustomerGetCustomers({
    query: { search_term: term, page_size: 5 },
  })
  const customers = response.data?.data
  if (!customers) {
    lookupError.value = LOOKUP_FAILED
    return null
  }
  const exact = customers.find((c) => c.code.toLowerCase() === term.toLowerCase())
  if (exact) return exact.code
  if (customers.length === 0) lookupError.value = NOT_FOUND
  else if (customers.length > 1) lookupError.value = AMBIGUOUS
  else return customers[0]!.code
  return null
}

const onScan = async (term: string) => {
  if (searching.value || loading.value) return
  lookupError.value = null
  searching.value = true
  try {
    const code = await resolveCustomerCode(term)
    if (code) await start(code)
  } catch {
    lookupError.value = LOOKUP_FAILED
  } finally {
    searching.value = false
  }
}
</script>
