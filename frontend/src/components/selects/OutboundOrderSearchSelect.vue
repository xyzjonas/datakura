<template>
  <q-select
    v-model="modelValue"
    :dense="dense"
    outlined
    :label="label"
    :hint="hint"
    :disable="disable"
    :options="options"
    :option-label="optionLabel"
    option-value="code"
    use-input
    clearable
    :multiple="false"
    clear-icon="sym_o_close_small"
    @filter="filterFn"
  >
    <template #no-option>
      <q-item>
        <q-item-section class="text-grey">Žádné výsledky</q-item-section>
      </q-item>
    </template>
  </q-select>
</template>

<script setup lang="ts">
import type { ManufacturingOrderOutboundOrderRefSchema } from '@/client'
import { warehouseApiRoutesOutboundOrdersGetOutboundOrders } from '@/client/sdk.gen'
import { ref } from 'vue'

const MAX_LEN = 10

withDefaults(
  defineProps<{
    label?: string
    hint?: string
    disable?: boolean
    dense?: boolean
  }>(),
  {
    label: 'Objednávka (OP)',
    hint: undefined,
    disable: false,
    dense: false,
  },
)

const modelValue = defineModel<ManufacturingOrderOutboundOrderRefSchema | null>({ default: null })

const options = ref<ManufacturingOrderOutboundOrderRefSchema[]>([])

const optionLabel = (opt: ManufacturingOrderOutboundOrderRefSchema) =>
  opt.customer_name ? `${opt.code} - ${opt.customer_name}` : opt.code

async function filterFn(val: string, update: (fn: () => void) => void, abort: () => void) {
  // empty input -> most recently created orders, typing -> search
  const result = await warehouseApiRoutesOutboundOrdersGetOutboundOrders({
    query: { search_term: val || undefined, ordering: '-created', page_size: MAX_LEN },
  })
  if (result.error) {
    abort()
    return
  }
  const found = (result.data?.data ?? []).slice(0, MAX_LEN).map((order) => ({
    code: order.code,
    customer_name: order.customer.name,
  }))
  update(() => {
    options.value = found
  })
}
</script>
