<template>
  <div>
    <ScanInput
      v-if="scannerMode"
      v-model:error="error"
      :loading="loading"
      label="Vyhledat podle kódu..."
      @scan="search"
    />
    <q-input
      v-else
      v-model.trim="text"
      dense
      outlined
      clearable
      clear-icon="sym_o_close_small"
      placeholder="Vyhledat podle kódu..."
      :loading="loading"
      data-test="code-search-input"
      @keydown.enter.prevent="search(text)"
    >
      <template #prepend>
        <q-icon name="sym_o_barcode_scanner" />
      </template>
    </q-input>

    <QuickSellOfferDialog v-if="customerMatch" v-model="customerOpen" :customer="customerMatch" />
    <CodeSearchResultDialog v-model="resultOpen" :code="lastCode" :matches="matches" />
  </div>
</template>

<script setup lang="ts">
import { useAppSettings } from '@/composables/use-app-settings'
import { useCodeFinder } from '@/composables/use-code-finder'
import { useQuasar } from 'quasar'
import { ref } from 'vue'
import ScanInput from './mobile/ScanInput.vue'
import CodeSearchResultDialog from './CodeSearchResultDialog.vue'
import QuickSellOfferDialog from './QuickSellOfferDialog.vue'

/**
 * The one place to look up a barcode or any other code: opens the page of the entity it
 * denotes, or says what it is when there is no (single) page to go to.
 */
const $q = useQuasar()
const { scannerMode } = useAppSettings()
const { find, loading, matches, customerMatch } = useCodeFinder()

const text = ref('')
const error = ref<string | null>(null)
const lastCode = ref('')
const resultOpen = ref(false)
const customerOpen = ref(false)

const search = async (value: string | null) => {
  const code = (value ?? '').trim()
  if (!code || loading.value) return
  lastCode.value = code

  const outcome = await find(code, { offerCustomer: scannerMode.value })
  if (outcome === 'navigated') {
    text.value = ''
  } else if (outcome === 'customer') {
    customerOpen.value = true
  } else if (outcome === 'ambiguous') {
    resultOpen.value = true
  } else if (outcome === 'not-found') {
    const message = `Kód „${code}“ nebyl nalezen`
    if (scannerMode.value) error.value = message
    else $q.notify({ type: 'warning', message })
  }
}
</script>
