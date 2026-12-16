<template>
  <q-btn flat round dense icon="sym_o_more_vert" data-test="menu">
    <q-menu>
      <q-list dense class="min-w-[200px]">
        <q-item v-close-popup clickable data-test="base-price" @click="basePriceOpen = true">
          <q-item-section avatar><q-icon name="sym_o_calculate" /></q-item-section>
          <q-item-section class="text-nowrap">
            Přepočítat základní prodejní ceny<span
              v-if="total !== undefined"
              data-test="base-price-total"
            >
              ({{ total }})</span
            >
          </q-item-section>
        </q-item>
        <q-item v-close-popup clickable :disable="exporting" data-test="export" @click="exportXlsx">
          <q-item-section avatar><q-icon name="sym_o_download" /></q-item-section>
          <q-item-section>
            Export do Excelu<span v-if="total !== undefined" data-test="export-total">
              ({{ total }})</span
            >
          </q-item-section>
        </q-item>
        <q-item v-close-popup clickable data-test="import" @click="importOpen = true">
          <q-item-section avatar><q-icon name="sym_o_upload" /></q-item-section>
          <q-item-section>Import z Excelu</q-item-section>
        </q-item>
        <q-item
          v-close-popup
          clickable
          :disable="backingUp"
          data-test="backup"
          @click="backUpCatalog"
        >
          <q-item-section avatar><q-icon name="sym_o_backup" /></q-item-section>
          <q-item-section>Zálohovat katalog</q-item-section>
        </q-item>
      </q-list>
    </q-menu>
  </q-btn>
  <ProductImportDialog v-model="importOpen" @imported="emit('imported')" />
  <ProductBasePriceRecalculationDialog
    v-model="basePriceOpen"
    :filters="filters"
    @recalculated="emit('imported')"
  />
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesProductBackupsCreateProductBackup,
  warehouseApiRoutesProductExportProducts,
  type WarehouseApiRoutesProductExportProductsData,
} from '@/client'
import ProductBasePriceRecalculationDialog from '@/components/product/ProductBasePriceRecalculationDialog.vue'
import ProductImportDialog from '@/components/product/ProductImportDialog.vue'
import { useApi } from '@/composables/use-api'
import { useQuasar } from 'quasar'
import { ref } from 'vue'

const props = defineProps<{
  // the active list filters - the export and the base price recalculation respect them
  filters: NonNullable<WarehouseApiRoutesProductExportProductsData['query']>
  // number of products matching the filters (= rows that will be exported)
  total?: number
}>()
const emit = defineEmits<{ imported: [] }>()

const $q = useQuasar()
const { onResponse } = useApi()
const backingUp = ref(false)
const exporting = ref(false)
const importOpen = ref(false)
const basePriceOpen = ref(false)

const backUpCatalog = async () => {
  backingUp.value = true
  try {
    if (onResponse(await warehouseApiRoutesProductBackupsCreateProductBackup())) {
      $q.notify({
        type: 'info',
        message: 'Záloha katalogu byla zařazena do fronty',
        caption: 'Najdete ji v Nastavení → Zálohy',
      })
    }
  } finally {
    backingUp.value = false
  }
}

const exportXlsx = async () => {
  exporting.value = true
  try {
    const response = await warehouseApiRoutesProductExportProducts({ query: props.filters })
    if (response.error) {
      onResponse(response)
      return
    }
    const blobUrl = URL.createObjectURL(response.data as unknown as Blob)
    const link = document.createElement('a')
    link.href = blobUrl
    link.download = `products-${new Date().toISOString().slice(0, 10)}.xlsx`
    link.click()
    URL.revokeObjectURL(blobUrl)
  } finally {
    exporting.value = false
  }
}
</script>
