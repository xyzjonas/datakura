<template>
  <q-select
    ref="selectRef"
    v-model="modelValue"
    outlined
    clearable
    use-input
    fill-input
    emit-value
    map-options
    hide-hint
    option-value="code"
    option-label="label"
    :options="options"
    :label="label"
    :dense="dense"
    :autofocus="autofocus"
    clear-icon="sym_o_close_small"
    placeholder="...hledat místo"
    @filter="filterFn"
    @keyup.enter="onEnter"
  >
    <template #no-option>
      <q-item>
        <q-item-section class="text-grey">Žádná místa</q-item-section>
      </q-item>
    </template>
  </q-select>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesWarehouseGetWarehouseLocations,
  type WarehouseLocationSchema,
} from '@/client'
import { locationMatchesCode } from '@/utils/scan-classifier'
import { ref, useTemplateRef } from 'vue'

withDefaults(
  defineProps<{
    label?: string
    dense?: boolean
    autofocus?: boolean
  }>(),
  {
    label: 'Cílové místo',
    dense: true,
    autofocus: false,
  },
)

const modelValue = defineModel<string | null | undefined>()

type SelectOption = { code: string; label: string }
const options = ref<SelectOption[]>([])
let allLocations: WarehouseLocationSchema[] = []

const load = async () => {
  const result = await warehouseApiRoutesWarehouseGetWarehouseLocations({
    query: { page_size: 500 },
  })
  allLocations = result.data?.data ?? []
  options.value = allLocations.map((l) => ({
    code: l.code,
    label: `${l.code} (${l.warehouse_name})`,
  }))
}

load()

const selectRef = useTemplateRef<{ focus: () => void; hidePopup: () => void }>('selectRef')

const focus = () => selectRef.value?.focus()
defineExpose({ focus })

/** Scanner wedge: typed/scanned text + Enter selects the exact (case-insensitive) code match. */
const onEnter = (e: KeyboardEvent) => {
  const q = (e.target as HTMLInputElement).value.trim().toLowerCase()
  if (!q) return
  const match = allLocations.find((l) => locationMatchesCode(l, q))
  if (!match) return
  modelValue.value = match.code
  selectRef.value?.hidePopup()
}

const filterFn = (value: string, update: (fn: () => void) => void) => {
  const q = value.toLowerCase()
  update(() => {
    options.value = allLocations
      .filter((l) => l.code.toLowerCase().includes(q) || l.code_alias?.toLowerCase().includes(q))
      .map((l) => ({ code: l.code, label: `${l.code} (${l.warehouse_name})` }))
  })
}
</script>
