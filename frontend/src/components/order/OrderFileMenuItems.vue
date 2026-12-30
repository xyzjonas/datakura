<template>
  <DocumentMenuItem
    icon="sym_o_download"
    label="Exportovat (JSON)"
    data-test="order-export"
    @click="exportOrder"
  />
  <DocumentMenuItem
    icon="sym_o_upload"
    label="Importovat (JSON)"
    data-test="order-import"
    :disable="importing"
    @click="pickFile"
  />
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesInboundOrdersExportInboundOrder,
  warehouseApiRoutesInboundOrdersImportInboundOrder,
  warehouseApiRoutesOutboundCalculationsExportOutboundCalculation,
  warehouseApiRoutesOutboundCalculationsImportOutboundCalculation,
  warehouseApiRoutesOutboundOrdersExportOutboundOrder,
  warehouseApiRoutesOutboundOrdersImportOutboundOrder,
} from '@/client/sdk.gen'
import DocumentMenuItem from '@/components/document/DocumentMenuItem.vue'
import { useApi } from '@/composables/use-api'
import { useAppRouter } from '@/composables/use-app-router'
import { useQuasar } from 'quasar'
import { ref } from 'vue'

/** "Export / import (JSON)" entries of an order detail menu (OP, N and OV alike). */
const props = defineProps<{
  kind: 'outbound_order' | 'outbound_calculation' | 'inbound_order'
  code: string
}>()

const $q = useQuasar()
const { onResponse } = useApi()
const { goToOrderOut, goToOrderIn, goToCalculation } = useAppRouter()

const importing = ref(false)

const fetchExport = () => {
  switch (props.kind) {
    case 'outbound_order':
      return warehouseApiRoutesOutboundOrdersExportOutboundOrder({
        path: { order_code: props.code },
        parseAs: 'blob',
      })
    case 'outbound_calculation':
      return warehouseApiRoutesOutboundCalculationsExportOutboundCalculation({
        path: { calculation_code: props.code },
        parseAs: 'blob',
      })
    default:
      return warehouseApiRoutesInboundOrdersExportInboundOrder({
        path: { order_code: props.code },
        parseAs: 'blob',
      })
  }
}

/** Runs the import call of the kind, resolves to the code of the created order. */
const sendImport = async (file: File): Promise<string | undefined> => {
  const body = { file }
  switch (props.kind) {
    case 'outbound_order':
      return onResponse(await warehouseApiRoutesOutboundOrdersImportOutboundOrder({ body }))?.data
        .code
    case 'outbound_calculation':
      return onResponse(
        await warehouseApiRoutesOutboundCalculationsImportOutboundCalculation({ body }),
      )?.data.code
    default:
      return onResponse(await warehouseApiRoutesInboundOrdersImportInboundOrder({ body }))?.data
        .code
  }
}

const goToDetail = (code: string) =>
  ({
    outbound_order: goToOrderOut,
    outbound_calculation: goToCalculation,
    inbound_order: goToOrderIn,
  })[props.kind](code)

const exportOrder = async () => {
  const response = await fetchExport()
  if (response.error || !response.data) {
    $q.notify({ type: 'negative', message: 'Export se nepodařilo vytvořit.' })
    return
  }
  const blobUrl = URL.createObjectURL(response.data as unknown as Blob)
  const link = document.createElement('a')
  link.href = blobUrl
  link.download = `${props.code}.json`
  link.click()
  setTimeout(() => URL.revokeObjectURL(blobUrl), 100)
}

const importFile = async (file: File) => {
  importing.value = true
  try {
    const code = await sendImport(file)
    if (code) {
      $q.notify({ type: 'positive', message: `Vytvořeno: ${code}` })
      goToDetail(code)
    }
  } finally {
    importing.value = false
  }
}

// the menu closes (and unmounts) on click, so the picker can't be a template element
const pickFile = () => {
  const input = document.createElement('input')
  input.type = 'file'
  input.accept = 'application/json,.json'
  input.onchange = () => {
    const file = input.files?.[0]
    if (file) void importFile(file)
  }
  input.click()
}
</script>
