<template>
  <q-btn
    v-if="selection.allFiltered || selection.codes.length"
    color="primary"
    no-caps
    icon="sym_o_download"
    :label="`Export do ABRA (${count})`"
    :loading="loading"
    :disable="selection.unconfirmed > 0"
    data-test="bulk-export"
    @click="download"
  >
    <q-tooltip v-if="selection.unconfirmed > 0">
      Nepotvrzené faktury (bez DUZP) nelze exportovat: {{ selection.unconfirmed }}
    </q-tooltip>
  </q-btn>
</template>

<script setup lang="ts">
import { warehouseApiRoutesInvoicesExportInvoices } from '@/client/sdk.gen'
import { useInvoicesQuery } from '@/composables/query/use-invoices-query'
import { useQuasar } from 'quasar'
import { computed, ref } from 'vue'
import type { InvoiceSelection } from './invoice-selection'

const props = defineProps<{ direction: 'inbound' | 'outbound' }>()

const selection = defineModel<InvoiceSelection>('selection', { required: true })

const { filterParams } = useInvoicesQuery()
const $q = useQuasar()
const loading = ref(false)

const count = computed(() =>
  selection.value.allFiltered ? selection.value.total : selection.value.codes.length,
)

const FALLBACK_FILENAME = 'abra-export.xml'

const filenameOf = (response: Response | undefined) =>
  response?.headers.get('Content-Disposition')?.match(/filename="([^"]+)"/)?.[1] ??
  FALLBACK_FILENAME

const download = async () => {
  loading.value = true
  try {
    // "all filtered" is resolved on the server, so thousands of codes are never sent
    const body = selection.value.allFiltered
      ? { filters: { direction: props.direction, ...filterParams.value } }
      : { codes: selection.value.codes }
    const result = await warehouseApiRoutesInvoicesExportInvoices({ body, parseAs: 'blob' })
    if (result.error || !result.data) {
      $q.notify({ type: 'negative', message: 'Export se nepodařilo vytvořit.' })
      return
    }
    const blobUrl = URL.createObjectURL(result.data as unknown as Blob)
    const link = document.createElement('a')
    link.href = blobUrl
    link.download = filenameOf(result.response)
    link.click()
    setTimeout(() => URL.revokeObjectURL(blobUrl), 100)
  } finally {
    loading.value = false
  }
}
</script>
