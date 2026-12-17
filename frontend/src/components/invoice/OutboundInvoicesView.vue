<template>
  <div class="flex-1">
    <div class="mb-2 flex items-center justify-between">
      <div>
        <h1>Přehled vydaných faktur</h1>
        <h5 class="mt-2 text-gray-5">Systémově generované faktury pro odběratele</h5>
      </div>
      <InvoicesBulkExportButton v-model:selection="selection" direction="outbound" />
    </div>

    <InvoicesBaseTable
      v-model:selection="selection"
      :fetch-invoices="fetchInvoices"
      direction="outbound"
    />
  </div>
</template>

<script setup lang="ts">
import { warehouseApiRoutesInvoicesGetOutboundInvoices, type InvoiceSchema } from '@/client'
import { useApi } from '@/composables/use-api'
import { useInvoicesQuery } from '@/composables/query/use-invoices-query'
import { useTableSort } from '@/composables/use-table-sort'
import { ref, type Ref } from 'vue'
import InvoicesBulkExportButton from './InvoicesBulkExportButton.vue'
import { emptyInvoiceSelection, type InvoiceSelection } from './invoice-selection'
import InvoicesBaseTable, { type Pagination } from './InvoicesBaseTable.vue'

const { onResponse } = useApi()
const { page, pageSize, filterParams } = useInvoicesQuery()
const selection = ref<InvoiceSelection>(emptyInvoiceSelection())
const { ordering } = useTableSort()

const fetchInvoices = async (pagination: Ref<Pagination>, loading: Ref<boolean>) => {
  loading.value = true
  try {
    const response = await warehouseApiRoutesInvoicesGetOutboundInvoices({
      query: {
        page: page.value,
        page_size: pageSize.value,
        ordering: ordering.value,
        ...filterParams.value,
      },
    })
    const data = onResponse(response)
    if (data) {
      pagination.value.rowsNumber = data.count
      return data.data
    }
  } finally {
    setTimeout(() => (loading.value = false), 300)
  }

  return [] as InvoiceSchema[]
}
</script>
