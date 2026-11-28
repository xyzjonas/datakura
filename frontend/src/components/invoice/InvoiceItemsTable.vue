<template>
  <ForegroundPanel class="overflow-hidden">
    <div class="flex flex-wrap items-center justify-between gap-3 p-4">
      <div>
        <div class="text-xs uppercase tracking-wide text-gray-5">Celkem</div>
        <div class="mt-1 text-2xl font-semibold text-primary">
          {{ formatCents(totalCents) }} {{ currency }}
        </div>
      </div>
      <div v-if="editing" class="flex gap-2">
        <q-btn flat label="Zrušit" :disable="saving" @click="cancel" />
        <q-btn
          unelevated
          color="primary"
          icon="sym_o_save"
          label="Uložit položky"
          :loading="saving"
          :disable="!hasChanges"
          @click="save"
        />
      </div>
      <q-btn
        v-else
        outline
        color="primary"
        icon="edit"
        label="Upravit položky"
        @click="startEditing"
      />
    </div>

    <q-markup-table flat square class="border-t border-[#e8edf2] bg-transparent">
      <thead>
        <tr>
          <th class="text-left">Položka</th>
          <th class="text-left">Objednávka</th>
          <th class="text-right">Množství</th>
          <th class="text-right">Cena / MJ</th>
          <th class="text-right">Celkem</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="item in items" :key="item.id" :data-test="`invoice-item-${item.id}`">
          <td>
            <div class="font-semibold">
              {{ item.product_name }}
              <q-badge v-if="item.is_returned" color="warning" label="Vratka" />
            </div>
            <div class="text-xs text-gray-5">{{ item.product_code }}</div>
          </td>
          <td>{{ item.order_code ?? '-' }}</td>
          <template v-if="editing && draft[item.id]">
            <td class="text-right">
              <q-input
                v-model.number="draft[item.id]!.amount"
                dense
                outlined
                type="number"
                min="0"
                step="any"
                class="w-28 inline-block"
                :suffix="item.unit ?? ''"
                :data-test="`amount-${item.id}`"
              />
            </td>
            <td class="text-right">
              <q-input
                v-model.number="draft[item.id]!.unit_price"
                dense
                outlined
                type="number"
                min="0"
                step="0.01"
                class="w-28 inline-block"
                :suffix="currency"
                :data-test="`unit-price-${item.id}`"
              />
            </td>
          </template>
          <template v-else>
            <td class="text-right">{{ item.amount }} {{ item.unit ?? '' }}</td>
            <td class="text-right">{{ item.unit_price.toFixed(2) }} {{ currency }}</td>
          </template>
          <td class="text-right font-semibold" :data-test="`total-${item.id}`">
            {{ item.is_returned ? '-' : '' }}{{ formatCents(rowCents(item)) }} {{ currency }}
          </td>
        </tr>
      </tbody>
    </q-markup-table>
  </ForegroundPanel>
</template>

<script setup lang="ts">
import type { InvoiceItemSchema } from '@/client'
import ForegroundPanel from '@/components/ForegroundPanel.vue'
import { formatCents, rowTotalCents, sumCents, toAmount, toCents } from '@/utils/invoice-money'
import { computed, ref } from 'vue'

const props = defineProps<{
  items: InvoiceItemSchema[]
  currency: string
  saving?: boolean
}>()

const emit = defineEmits<{
  save: [rows: { id: number; amount: number; unit_price: number }[]]
}>()

type DraftRow = { amount: number; unit_price: number }

const editing = defineModel<boolean>('editing', { default: false })
const draft = ref<Record<number, DraftRow>>({})

const isChanged = (item: InvoiceItemSchema) => {
  const row = draft.value[item.id]
  return (
    !!row &&
    (toAmount(Number(row.amount)) !== toAmount(item.amount) ||
      toCents(Number(row.unit_price)) !== toCents(item.unit_price))
  )
}

// an untouched row keeps its frozen total, a changed one is recomputed (as the server does)
const rowCents = (item: InvoiceItemSchema) => {
  const row = draft.value[item.id]
  if (!editing.value || !row || !isChanged(item)) {
    return toCents(item.total_price)
  }
  return rowTotalCents(Number(row.amount), Number(row.unit_price))
}

const totalCents = computed(() =>
  sumCents(
    props.items.map((item) => ({
      total_price: rowCents(item) / 100,
      is_returned: item.is_returned,
    })),
  ),
)

const changedItems = computed(() => props.items.filter(isChanged))
const isValid = computed(() =>
  changedItems.value.every((item) => {
    const row = draft.value[item.id]!
    return Number(row.amount) > 0 && Number(row.unit_price) >= 0
  }),
)
const hasChanges = computed(() => changedItems.value.length > 0 && isValid.value)

const startEditing = () => {
  draft.value = Object.fromEntries(
    props.items.map((item) => [item.id, { amount: item.amount, unit_price: item.unit_price }]),
  )
  editing.value = true
}

const cancel = () => {
  draft.value = {}
  editing.value = false
}

const save = () => {
  emit(
    'save',
    changedItems.value.map((item) => ({
      id: item.id,
      amount: Number(draft.value[item.id]!.amount),
      unit_price: Number(draft.value[item.id]!.unit_price),
    })),
  )
}
</script>
