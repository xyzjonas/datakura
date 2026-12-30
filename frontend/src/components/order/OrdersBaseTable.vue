<template>
  <div>
    <q-table
      :rows="orders"
      :columns="sortableColumns"
      :loading="loading"
      loading-label="Načítám"
      flat
      v-model:pagination="pagination"
      @request="onPaginationChange"
      no-data-label="Žádné objednávky nenalezeny"
      :rows-per-page-options="[10, 30, 50, 100]"
      class="bg-transparent"
      :grid="$q.screen.lt.sm"
    >
      <template #item="props">
        <div class="q-pa-xs col-12">
          <component
            :is="orderGridCardComponent"
            :order="props.row"
            :detail-route-name="detailRouteName"
          />
        </div>
      </template>

      <template #top-left>
        <div class="flex gap-2 items-start flex-wrap">
          <SearchInput
            v-model="search"
            placeholder="Vyhledat objednávku"
            clearable
            :debounce="300"
            class="min-w-[260px] flex-1"
          ></SearchInput>
          <StockProductSearchSelect
            v-model="stockProductCode"
            label="Produkt v objednávce"
            hint=""
            class="min-w-[300px] flex-1"
          />
          <IncludeAllToggle v-model="includeAll" />
        </div>
      </template>
      <template #body-cell-code="props">
        <q-td>
          <router-link
            :to="{ name: detailRouteName, params: { code: props.row.code } }"
            class="link"
            >{{ props.row.code }}</router-link
          >
        </q-td>
      </template>
      <template #body-cell-externalCode="props">
        <q-td>
          {{ props.row.external_code }}
          <DuplicateCodeBadge :codes="props.row.duplicate_external_codes" />
        </q-td>
      </template>
      <template #body-cell-state="props">
        <q-td>
          <component :is="orderStateBadgeComponent" :state="props.row.state" />
        </q-td>
      </template>
      <template #body-cell-warehouseOrder="props">
        <q-td>
          <router-link
            v-if="
              props.row.warehouse_orders.filter(
                (order: InboundOrderSchema) =>
                  order.state !== 'completed' && order.state !== 'cancelled',
              ).length > 0
            "
            :to="{
              name: warehouseDetailRouteName,
              params: {
                code: props.row.warehouse_orders.filter(
                  (order: { state: string; code: string }) =>
                    order.state !== 'completed' && order.state !== 'cancelled',
                )[0].code,
              },
            }"
            class="link"
            >{{
              props.row.warehouse_orders.filter(
                (order: { state: string; code: string }) =>
                  order.state !== 'completed' && order.state !== 'cancelled',
              )[0].code
            }}
            <component
              :is="warehouseOrderStateBadgeComponent"
              :state="
                props.row.warehouse_orders.filter(
                  (order: { state: string; code: string }) =>
                    order.state !== 'completed' && order.state !== 'cancelled',
                )[0].state
              "
              class="ml-1"
          /></router-link>
        </q-td>
      </template>
      <template #body-cell-partner="props">
        <q-td>
          <CustomerLink :customer="props.row[partnerField]" />
        </q-td>
      </template>
    </q-table>
  </div>
</template>

<script setup lang="ts">
import DuplicateCodeBadge from './DuplicateCodeBadge.vue'
import { type InboundOrderSchema, type OutboundOrderSchema } from '@/client'
import IncludeAllToggle from '@/components/common/IncludeAllToggle.vue'
import InboundOrderGridCard from '@/components/order/InboundOrderGridCard.vue'
import InboundOrderStateBadge from '@/components/order/InboundOrderStateBadge.vue'
import OutboundOrderGridCard from '@/components/order/OutboundOrderGridCard.vue'
import OutboundOrderStateBadge from '@/components/order/OutboundOrderStateBadge.vue'
import InboundWarehouseOrderStateBadge from '@/components/putaway/InboundWarehouseOrderStateBadge.vue'
import OutboundWarehouseOrderStateBadge from '@/components/putaway/OutboundWarehouseOrderStateBadge.vue'
import SearchInput from '@/components/SearchInput.vue'
import StockProductSearchSelect from '@/components/selects/StockProductSearchSelect.vue'
import { useQueryProducts } from '@/composables/query/use-products-query'
import { useTableSort } from '@/composables/use-table-sort'
import { formatDateWithYear } from '@/utils/date'
import { calculateTotalPrice } from '@/utils/total-price'
import { type QTableColumn, type QTableProps } from 'quasar'
import { computed, onMounted, ref, watch, type Ref } from 'vue'
import { useRouter } from 'vue-router'
import CustomerLink from '../links/CustomerLink.vue'

const { page, pageSize, search, stockProductCode, includeAll } = useQueryProducts()

export type Pagination = NonNullable<QTableProps['pagination']>

const pagination = ref<Pagination>({
  rowsPerPage: pageSize.value,
  page: page.value,
  rowsNumber: pageSize.value,
})

type Order = InboundOrderSchema | OutboundOrderSchema

const props = defineProps<{
  fetchOrders: (pagination: Ref<Pagination>, loading: Ref<boolean>) => Promise<Order[]>
  orderType?: 'inbound' | 'outbound'
  detailRouteName?: string
  warehouseDetailRouteName?: string
  warehouseLabel?: string
  partnerLabel?: string
  partnerField?: 'supplier' | 'customer'
}>()

const orderType = props.orderType ?? 'inbound'
const detailRouteName = props.detailRouteName ?? 'inboundOrderDetail'
const warehouseDetailRouteName = props.warehouseDetailRouteName ?? 'warehouseInboundOrderDetail'
const warehouseLabel = props.warehouseLabel ?? 'Příjemka'
const partnerLabel = props.partnerLabel ?? 'Dodavatel'
const partnerField = props.partnerField ?? 'supplier'
const orderStateBadgeComponent = computed(() =>
  orderType === 'outbound' ? OutboundOrderStateBadge : InboundOrderStateBadge,
)
const warehouseOrderStateBadgeComponent = computed(() =>
  orderType === 'outbound' ? OutboundWarehouseOrderStateBadge : InboundWarehouseOrderStateBadge,
)
const orderGridCardComponent = computed(() =>
  orderType === 'outbound' ? OutboundOrderGridCard : InboundOrderGridCard,
)

const { ordering, onRequest, withSortable } = useTableSort(
  { code: 'code', state: 'state', created: 'created', partner: partnerField },
  pagination,
)

const orders = ref<Order[]>([])
const loading = ref(false)

const fetch = async () => {
  orders.value = await props.fetchOrders(pagination, loading)
}

onMounted(fetch)

const shouldNotFetch = () => {
  return pagination.value.rowsPerPage === pageSize.value && pagination.value.page === page.value
}

const onPaginationChange = async (requestProp: { pagination: QTableProps['pagination'] }) => {
  if (!requestProp.pagination) {
    return
  }
  if (onRequest(requestProp.pagination)) {
    return
  }

  pagination.value = requestProp.pagination
  if (shouldNotFetch()) {
    return
  }
  page.value = Number(pagination.value.page)
  setTimeout(() => (pageSize.value = Number(pagination.value.rowsPerPage)), 1)
  setTimeout(() => fetch(), 2)
}

const { currentRoute } = useRouter()
watch(currentRoute, () => {
  if (!shouldNotFetch()) {
    fetch()
  }
})

watch(search, fetch)
watch(stockProductCode, fetch)
watch(includeAll, fetch)
watch(ordering, fetch)

const columns: QTableColumn[] = [
  {
    name: 'code',
    field: 'code',
    label: 'Kód',
    align: 'left',
  },
  {
    name: 'partner',
    field: (order: Order) =>
      partnerField === 'supplier'
        ? ((order as InboundOrderSchema).supplier?.name ?? '')
        : ((order as OutboundOrderSchema).customer?.name ?? ''),
    label: partnerLabel,
    align: 'left',
  },
  ...(orderType === 'inbound'
    ? [
        {
          name: 'supplierInvoiceNumber',
          field: (order: InboundOrderSchema) => order.invoice?.external_code ?? '',
          label: 'Číslo faktury dodavatele',
          align: 'left',
        } as QTableColumn,
        {
          name: 'deliveryDate',
          field: (order: InboundOrderSchema) => order.requested_delivery_date,
          format: (val?: string | null) => formatDateWithYear(val),
          label: 'Datum dodání',
          align: 'left',
        } as QTableColumn,
      ]
    : []),
  {
    name: 'state',
    field: 'state',
    label: 'Stav',
    align: 'left',
  },
  {
    name: 'itemsCount',
    field: (order: InboundOrderSchema) => order.items?.length ?? 0,
    label: 'Počet položek',
    align: 'left',
  },
  {
    name: 'warehouseOrder',
    field: (order: InboundOrderSchema) => order.warehouse_order_codes?.join(', '),
    label: warehouseLabel,
    align: 'left',
  },
  {
    name: 'created',
    field: 'created',
    label: 'Datum vytvoření',
    format: (val: string) =>
      `${new Date(val).toLocaleDateString()} - ${new Date(val).toLocaleTimeString()}`,
    align: 'left',
  },
  {
    name: 'description',
    field: (order: Order) => order.description ?? '',
    label: 'Popis',
    align: 'left',
    style: 'max-width: 20rem; white-space: normal',
  },
  {
    name: 'externalCode',
    field: 'external_code',
    label: 'Číslo objednávky zákazníka',
    align: 'left',
  },
  {
    name: 'price',
    field: (order: InboundOrderSchema) => `${calculateTotalPrice(order.items)} ${order.currency}`,
    label: 'Celková částka',
    align: 'left',
  },
]
const sortableColumns = withSortable(columns)
</script>

<style lang="scss" scoped></style>
