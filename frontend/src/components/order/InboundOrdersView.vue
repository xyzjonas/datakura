<template>
  <div class="flex-1">
    <div class="mb-2 flex justify-between items-center">
      <div>
        <h1>Přehled vydaných objednávek</h1>
        <h5 class="text-gray-5 mt-2">Správa nákupních objednávek směřujících k dodavatelům</h5>
      </div>
      <q-btn
        color="primary"
        unelevated
        label="vytvořit"
        icon="sym_o_add"
        @click="newOrderDialog = true"
        class="mt-5 mx-4 sm:mx-0 sm:mt-0"
      />
    </div>
    <OrdersBaseTable
      :fetch-orders="fetchOrders"
      order-type="inbound"
      detail-route-name="inboundOrderDetail"
      warehouse-detail-route-name="warehouseInboundOrderDetail"
      warehouse-label="Příjemka"
      partner-label="Dodavatel"
      partner-field="supplier"
    />
    <NewOrderDialog
      v-model="newOrderDialog"
      title="Objednávka - příjem"
      @create-order="createOrder"
      ref="newOrderDialogComponent"
    ></NewOrderDialog>
  </div>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesInboundOrdersCreateInboundOrder,
  warehouseApiRoutesInboundOrdersGetInboundOrders,
  type InboundOrderCreateOrUpdateSchema,
} from '@/client'
import NewOrderDialog from '@/components/order/InboundOrderUpdateOrCreateDialog.vue'
import { useQueryProducts } from '@/composables/query/use-products-query'
import { useApi } from '@/composables/use-api'
import { useTableSort } from '@/composables/use-table-sort'
import router from '@/router'
import { useQuasar } from 'quasar'
import { ref, type Ref } from 'vue'
import OrdersBaseTable, { type Pagination } from './OrdersBaseTable.vue'

const { onResponse } = useApi()
const { page, pageSize, search, stockProductCode, includeAll } = useQueryProducts()
const { ordering } = useTableSort()

const fetchOrders = async (pagination: Ref<Pagination>, loading: Ref<boolean>) => {
  loading.value = true
  try {
    const res = await warehouseApiRoutesInboundOrdersGetInboundOrders({
      query: {
        page: page.value,
        page_size: pageSize.value,
        search_term: search.value,
        stock_product_code: stockProductCode.value ?? undefined,
        include_all: includeAll.value || undefined,
        ordering: ordering.value,
      },
    })
    const data = onResponse(res)
    if (data) {
      pagination.value.rowsNumber = data.count
      return data.data
    }
  } finally {
    setTimeout(() => (loading.value = false), 300)
  }

  return []
}

const newOrderDialog = ref(false)
const newOrderDialogComponent = ref<InstanceType<typeof NewOrderDialog>>()
const $q = useQuasar()
const createOrder = async (params: InboundOrderCreateOrUpdateSchema) => {
  const response = await warehouseApiRoutesInboundOrdersCreateInboundOrder({ body: params })
  const data = onResponse(response)
  if (data && newOrderDialogComponent.value) {
    newOrderDialogComponent.value.reset()
    $q.notify({
      type: 'positive',
      message: `vydaná objednávka úspěšně vytvořena: ${data.data.code}`,
    })
    router.push({ name: 'inboundOrderDetail', params: { code: data.data.code } })
  }
}
</script>

<style lang="scss" scoped></style>
