<template>
  <q-table
    :rows="rows"
    :columns="columns"
    :loading="loading"
    loading-label="Načítám"
    flat
    row-key="id"
    v-model:pagination="pagination"
    @request="onPaginationChange"
    no-data-label="Žádné korekce nenalezeny"
    :rows-per-page-options="[20, 50, 100]"
    class="bg-transparent"
  >
    <template #top-left>
      <div class="flex items-start gap-2 flex-wrap">
        <q-select
          v-model="status"
          :options="statusOptions"
          emit-value
          map-options
          clearable
          dense
          outlined
          label="Stav"
          clear-icon="sym_o_close_small"
          class="min-w-[180px]"
          data-test="adjustment-status-filter"
        />
        <DateRangeFilter v-model="range" placeholder="Datum" />
        <StockProductSearchSelect
          v-model="productCode"
          dense
          label="Produkt"
          class="min-w-[220px]"
        />
        <q-select
          v-if="users.length"
          v-model="userId"
          :options="users"
          option-value="id"
          option-label="username"
          label="Zadal"
          dense
          outlined
          clearable
          emit-value
          map-options
          clear-icon="sym_o_close_small"
          class="min-w-[160px]"
        />
      </div>
    </template>

    <template #body-cell-product="props">
      <q-td>
        <router-link
          class="link font-bold"
          :to="{ name: 'productDetail', params: { productCode: props.row.product_code } }"
          >{{ props.row.product_name }}</router-link
        >
        <div class="text-gray-5 text-xs">{{ props.row.product_code }}</div>
      </q-td>
    </template>

    <template #body-cell-item="props">
      <q-td>
        <router-link
          class="link"
          :to="{ name: 'warehouseItemDetail', params: { itemId: props.row.item_id } }"
          >#{{ props.row.item_id }}</router-link
        >
      </q-td>
    </template>

    <template #body-cell-delta="props">
      <q-td class="whitespace-nowrap font-bold text-right">
        <span :class="Number(props.row.delta) < 0 ? 'text-negative' : 'text-positive'">
          {{ Number(props.row.delta) > 0 ? '+' : '' }}{{ parseFloat(props.row.delta) }}
          {{ props.row.unit_of_measure }}
        </span>
      </q-td>
    </template>

    <template #body-cell-status="props">
      <q-td>
        <StockAdjustmentStatusBadge :status="props.row.status" />
        <div v-if="props.row.decided_by" class="text-gray-5 text-xs">
          {{ props.row.decided_by }}
        </div>
      </q-td>
    </template>

    <template #body-cell-actions="props">
      <q-td class="text-right whitespace-nowrap">
        <template v-if="canConfirm && props.row.status === 'pending'">
          <q-btn
            flat
            dense
            color="positive"
            icon="sym_o_check"
            data-test="adjustment-approve"
            @click="approve(props.row)"
          >
            <q-tooltip>Schválit</q-tooltip>
          </q-btn>
          <q-btn
            flat
            dense
            color="negative"
            icon="sym_o_close"
            data-test="adjustment-reject"
            @click="reject(props.row)"
          >
            <q-tooltip>Zamítnout</q-tooltip>
          </q-btn>
        </template>
      </q-td>
    </template>
  </q-table>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesStockAdjustmentsApproveStockAdjustment,
  warehouseApiRoutesStockAdjustmentsListStockAdjustments,
  warehouseApiRoutesStockAdjustmentsRejectStockAdjustment,
  warehouseApiRoutesUsersGetUsers,
  type StockAdjustmentSchema,
  type UserSchema,
} from '@/client'
import DateRangeFilter from '@/components/common/DateRangeFilter.vue'
import StockProductSearchSelect from '@/components/selects/StockProductSearchSelect.vue'
import { useApi } from '@/composables/use-api'
import { useAuth } from '@/composables/use-auth'
import { ADJUSTMENT_STATUS_LABELS } from '@/composables/use-stock-adjustment'
import { formatDateTimeLong } from '@/utils/date'
import { useQuasar, type QTableColumn, type QTableProps } from 'quasar'
import { computed, onMounted, ref, watch } from 'vue'
import StockAdjustmentStatusBadge from './StockAdjustmentStatusBadge.vue'

/** Whether the user may approve / reject the pending adjustments */
defineProps<{ canConfirm: boolean }>()

const emit = defineEmits<{ (e: 'changed'): void }>()

const $q = useQuasar()
const { onResponse } = useApi()
const { isAdmin } = useAuth()

const rows = ref<StockAdjustmentSchema[]>([])
const loading = ref(false)
const pagination = ref<NonNullable<QTableProps['pagination']>>({
  page: 1,
  rowsPerPage: 20,
  rowsNumber: 0,
})

const status = ref<string | null>(null)
const range = ref<{ from: string | null; to: string | null }>({ from: null, to: null })
const productCode = ref<string | null | undefined>(null)
const userId = ref<number | null>(null)
const users = ref<UserSchema[]>([])

const statusOptions = Object.entries(ADJUSTMENT_STATUS_LABELS).map(([value, label]) => ({
  value,
  label,
}))

const fetchRows = async () => {
  loading.value = true
  try {
    const response = await warehouseApiRoutesStockAdjustmentsListStockAdjustments({
      query: {
        page: pagination.value.page,
        page_size: pagination.value.rowsPerPage,
        status: (status.value ?? undefined) as 'pending' | 'confirmed' | 'rejected' | undefined,
        product_code: productCode.value || undefined,
        user_id: userId.value ?? undefined,
        date_from: range.value.from?.replace(/\//g, '-') || undefined,
        date_to: range.value.to?.replace(/\//g, '-') || undefined,
      },
    })
    const data = onResponse(response)?.data
    rows.value = data?.items ?? []
    pagination.value = { ...pagination.value, rowsNumber: data?.count ?? 0 }
  } finally {
    loading.value = false
  }
}

const onPaginationChange = (requestProp: { pagination: QTableProps['pagination'] }) => {
  const next = requestProp.pagination
  if (!next) return
  pagination.value = { ...pagination.value, page: next.page, rowsPerPage: next.rowsPerPage }
  fetchRows()
}

// any filter change starts from the first page again
watch([status, range, productCode, userId], () => {
  pagination.value = { ...pagination.value, page: 1 }
  fetchRows()
})

onMounted(async () => {
  fetchRows()
  // the users list is admin-only (403 otherwise)
  if (isAdmin.value) users.value = onResponse(await warehouseApiRoutesUsersGetUsers())?.data ?? []
})

const decide = async (
  row: StockAdjustmentSchema,
  call:
    | typeof warehouseApiRoutesStockAdjustmentsApproveStockAdjustment
    | typeof warehouseApiRoutesStockAdjustmentsRejectStockAdjustment,
  note = '',
) => {
  const response = await call({ path: { adjustment_id: row.id }, body: { note } })
  if (onResponse(response)) {
    await fetchRows()
    emit('changed')
  }
}

const approve = (row: StockAdjustmentSchema) =>
  decide(row, warehouseApiRoutesStockAdjustmentsApproveStockAdjustment)

const reject = (row: StockAdjustmentSchema) =>
  $q
    .dialog({
      title: 'Zamítnout korekci',
      message: 'Důvod (nepovinné)',
      prompt: { model: '', type: 'text' },
      cancel: true,
    })
    .onOk((note: string) =>
      decide(row, warehouseApiRoutesStockAdjustmentsRejectStockAdjustment, note),
    )

const columns = computed<QTableColumn[]>(() => [
  {
    name: 'created',
    field: 'created',
    label: 'Datum',
    align: 'left',
    format: (val: string) => formatDateTimeLong(val),
  },
  { name: 'product', field: 'product_name', label: 'Produkt', align: 'left' },
  { name: 'item', field: 'item_id', label: 'Položka', align: 'left' },
  {
    name: 'location',
    field: 'location_code',
    label: 'Místo',
    align: 'left',
    format: (val: string | null) => val ?? '-',
  },
  { name: 'delta', field: 'delta', label: 'Změna', align: 'right' },
  { name: 'requestedBy', field: 'requested_by', label: 'Zadal', align: 'left' },
  { name: 'note', field: 'note', label: 'Poznámka', align: 'left' },
  { name: 'status', field: 'status', label: 'Stav', align: 'left' },
  { name: 'actions', field: 'id', label: '', align: 'right' },
])
</script>
