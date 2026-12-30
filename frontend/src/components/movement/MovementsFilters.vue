<template>
  <div class="flex items-start gap-2 flex-wrap">
    <SearchInput
      v-model="search"
      placeholder="Hledat produkt"
      clearable
      :debounce="300"
      class="min-w-[200px]"
      data-test="movement-search"
    />
    <DateRangeFilter v-model="range" placeholder="Datum pohybu" />
    <StockProductSearchSelect v-model="product" dense label="Produkt" class="min-w-[220px]" />
    <WarehouseLocationSearchSelect
      v-model="locationFrom"
      dense
      label="Z místa"
      class="min-w-[180px]"
    />
    <WarehouseLocationSearchSelect
      v-model="locationTo"
      dense
      label="Na místo"
      class="min-w-[180px]"
    />
    <q-input
      v-model.trim="batch"
      label="Šarže"
      dense
      outlined
      clearable
      clear-icon="sym_o_close_small"
      :debounce="300"
      class="min-w-[140px]"
      data-test="movement-batch"
    />
    <q-input
      v-model.trim="orderCode"
      label="Příjemka / výdejka"
      dense
      outlined
      clearable
      clear-icon="sym_o_close_small"
      :debounce="300"
      class="min-w-[160px]"
      data-test="movement-order"
    />
    <q-select
      v-if="isAdmin"
      v-model="workerId"
      :options="users"
      option-value="id"
      option-label="username"
      label="Pracovník"
      dense
      outlined
      clearable
      emit-value
      map-options
      clear-icon="sym_o_close_small"
      class="min-w-[160px]"
      data-test="movement-worker"
    />
    <q-btn
      v-if="hasFilters"
      flat
      dense
      no-caps
      icon="sym_o_filter_alt_off"
      label="Zrušit filtry"
      data-test="movement-reset"
      @click="filters = emptyMovementFilters()"
    />
  </div>
</template>

<script setup lang="ts">
import { warehouseApiRoutesUsersGetUsers, type UserSchema } from '@/client'
import DateRangeFilter from '@/components/common/DateRangeFilter.vue'
import SearchInput from '@/components/SearchInput.vue'
import StockProductSearchSelect from '@/components/selects/StockProductSearchSelect.vue'
import WarehouseLocationSearchSelect from '@/components/selects/WarehouseLocationSearchSelect.vue'
import { emptyMovementFilters, type MovementFilters } from '@/composables/query/use-movements-query'
import { useApi } from '@/composables/use-api'
import { useAuth } from '@/composables/use-auth'
import { computed, onMounted, ref } from 'vue'

const filters = defineModel<MovementFilters>({ required: true })

const { onResponse } = useApi()
const { isAdmin } = useAuth()

const hasFilters = computed(
  () => JSON.stringify(filters.value) !== JSON.stringify(emptyMovementFilters()),
)

/** Two-way binding of one filter field (the model is replaced, never mutated). */
const field = <K extends keyof MovementFilters>(key: K) =>
  computed<MovementFilters[K]>({
    get: () => filters.value[key],
    // q-input clearable emits null
    set: (value) =>
      (filters.value = {
        ...filters.value,
        [key]: value ?? (typeof filters.value[key] === 'string' ? '' : null),
      }),
  })

const search = field('search')
const range = field('range')
const product = field('product')
const locationFrom = field('locationFrom')
const locationTo = field('locationTo')
const batch = field('batch')
const orderCode = field('orderCode')
const workerId = field('workerId')

const users = ref<UserSchema[]>([])

onMounted(async () => {
  // the users list is admin-only (403 otherwise)
  if (!isAdmin.value) return
  const data = onResponse(await warehouseApiRoutesUsersGetUsers())
  users.value = data?.data ?? []
})
</script>
