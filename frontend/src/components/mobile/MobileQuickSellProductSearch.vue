<template>
  <div class="flex flex-col gap-3">
    <ScanInput
      v-model:error="error"
      label="Naskenujte zboží"
      :loading="loading"
      @scan="(code) => emit('scan', code)"
    />

    <q-input
      v-model="term"
      outlined
      clearable
      debounce="300"
      autocomplete="off"
      label="Nebo hledejte podle názvu / kódu / čárového kódu"
      :loading="searching"
      hide-bottom-space
      data-test="product-search"
    >
      <template #prepend>
        <q-icon name="sym_o_search" />
      </template>
    </q-input>

    <div v-if="results.length" class="flex flex-col gap-2" data-test="product-results">
      <button
        v-for="product in results"
        :key="product.code"
        type="button"
        class="rounded border p-3 text-left bg-transparent min-w-0"
        data-test="product-result"
        @click="emit('select', product)"
      >
        <div class="text-base font-bold break-words">{{ product.name }}</div>
        <div class="text-xs text-muted break-all">{{ product.code }}</div>
      </button>
    </div>
    <div v-else-if="searched" class="text-base text-muted" data-test="product-no-results">
      Nic nenalezeno.
    </div>
  </div>
</template>

<script setup lang="ts">
import { warehouseApiRoutesProductGetProducts, type ProductSchema } from '@/client'
import { ref, watch } from 'vue'
import ScanInput from './ScanInput.vue'

/**
 * First step of a quick sell: scan a code (`scan`) or find a physical product by typing its
 * name, code or barcode (`select`).
 */
defineProps<{ loading?: boolean }>()

const emit = defineEmits<{
  (e: 'scan', code: string): void
  (e: 'select', product: ProductSchema): void
}>()

/** error of the scan, shown under the scan input */
const error = defineModel<string | null>('error', { default: null })

const PAGE_SIZE = 20

const term = ref<string | null>('')
const results = ref<ProductSchema[]>([])
const searching = ref(false)
const searched = ref(false)

let latest = 0
watch(term, async (value) => {
  const query = (value ?? '').trim()
  const request = ++latest
  if (!query) {
    results.value = []
    searched.value = false
    searching.value = false
    return
  }
  searching.value = true
  try {
    const response = await warehouseApiRoutesProductGetProducts({
      query: { search_term: query, page_size: PAGE_SIZE },
    })
    if (request !== latest) return
    results.value = (response.data?.data ?? []).filter((p) => !p.non_physical)
    searched.value = true
  } catch {
    if (request !== latest) return
    results.value = []
    searched.value = false
    error.value = 'Zboží se nepodařilo vyhledat'
  } finally {
    if (request === latest) searching.value = false
  }
})
</script>
