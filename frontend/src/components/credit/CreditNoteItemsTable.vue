<template>
  <ForegroundPanel class="overflow-hidden">
    <div class="flex flex-wrap items-center justify-between gap-3 p-4">
      <div class="flex gap-8">
        <div>
          <div class="text-xs uppercase tracking-wide text-gray-5">Celkem bez DPH</div>
          <div class="mt-1 text-2xl font-semibold" data-test="total-net">
            {{ formatCents(netCents) }} {{ currency }}
          </div>
        </div>
        <div>
          <div class="text-xs uppercase tracking-wide text-gray-5">Celkem s DPH</div>
          <div class="mt-1 text-2xl font-semibold text-primary" data-test="total-gross">
            {{ formatCents(grossCents) }} {{ currency }}
          </div>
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
          data-test="save-items"
          @click="save"
        />
      </div>
      <q-btn
        v-else
        outline
        color="primary"
        icon="edit"
        label="Upravit položky"
        data-test="edit-items"
        @click="startEditing"
      />
    </div>

    <q-markup-table flat square class="border-t border-[#e8edf2] bg-transparent">
      <thead>
        <tr>
          <th class="text-left">Položka</th>
          <th class="text-right">Množství</th>
          <th class="text-right">Cena / MJ</th>
          <th class="text-right">DPH</th>
          <th class="text-right">Celkem</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="item in items" :key="item.id" :data-test="`credit-note-item-${item.id}`">
          <td>
            <div class="font-semibold">{{ item.product.name }}</div>
            <div class="text-xs text-gray-5">{{ item.product.code }}</div>
          </td>
          <template v-if="editing && draft[item.id]">
            <td class="text-right">
              <q-input
                v-model.number="draft[item.id]!.amount"
                dense
                outlined
                type="number"
                min="0"
                step="any"
                class="inline-block w-28"
                :suffix="item.product.unit"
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
                class="inline-block w-28"
                :suffix="currency"
                :data-test="`unit-price-${item.id}`"
              />
            </td>
            <td class="text-right">
              <q-input
                v-model.number="draft[item.id]!.tax_rate"
                dense
                outlined
                type="number"
                min="0"
                max="100"
                step="any"
                class="inline-block w-24"
                suffix="%"
                :data-test="`tax-rate-${item.id}`"
              />
            </td>
          </template>
          <template v-else>
            <td class="text-right">{{ item.amount }} {{ item.product.unit }}</td>
            <td class="text-right">{{ item.unit_price.toFixed(2) }} {{ currency }}</td>
            <td class="text-right">{{ item.tax_rate }} %</td>
          </template>
          <td class="text-right font-semibold" :data-test="`total-${item.id}`">
            {{ formatCents(rowCents(item)) }} {{ currency }}
          </td>
        </tr>
      </tbody>
    </q-markup-table>
  </ForegroundPanel>
</template>

<script setup lang="ts">
import type { CreditNoteItemSchema } from '@/client'
import ForegroundPanel from '@/components/ForegroundPanel.vue'
import {
  formatCents,
  rowTotalCents,
  toAmount,
  toCents,
  totalWithTaxCents,
} from '@/utils/invoice-money'
import { computed, ref } from 'vue'

const props = defineProps<{
  items: CreditNoteItemSchema[]
  currency: string
  saving?: boolean
}>()

const emit = defineEmits<{
  save: [rows: { id: number; amount: number; unit_price: number; tax_rate: number }[]]
}>()

type DraftRow = { amount: number; unit_price: number; tax_rate: number }

const editing = defineModel<boolean>('editing', { default: false })
const draft = ref<Record<number, DraftRow>>({})

const isChanged = (item: CreditNoteItemSchema) => {
  const row = draft.value[item.id]
  return (
    !!row &&
    (toAmount(Number(row.amount)) !== toAmount(item.amount) ||
      toCents(Number(row.unit_price)) !== toCents(item.unit_price) ||
      Number(row.tax_rate) !== item.tax_rate)
  )
}

// an untouched row keeps the total of the server, a changed one is recomputed (as it does)
const rowCents = (item: CreditNoteItemSchema) => {
  const row = draft.value[item.id]
  if (!editing.value || !row || !isChanged(item)) {
    return toCents(item.total_price)
  }
  return rowTotalCents(Number(row.amount), Number(row.unit_price))
}

const taxRate = (item: CreditNoteItemSchema) => {
  const row = draft.value[item.id]
  return editing.value && row ? Number(row.tax_rate) || 0 : item.tax_rate
}

const netCents = computed(() => props.items.reduce((sum, item) => sum + rowCents(item), 0))
const grossCents = computed(() =>
  totalWithTaxCents(
    props.items.map((item) => ({ cents: rowCents(item), tax_rate: taxRate(item) })),
  ),
)

const changedItems = computed(() => props.items.filter(isChanged))
const isValid = computed(() =>
  changedItems.value.every((item) => {
    const row = draft.value[item.id]!
    return (
      Number(row.amount) > 0 &&
      Number(row.unit_price) >= 0 &&
      Number(row.tax_rate) >= 0 &&
      Number(row.tax_rate) <= 100
    )
  }),
)
const hasChanges = computed(() => changedItems.value.length > 0 && isValid.value)

const startEditing = () => {
  draft.value = Object.fromEntries(
    props.items.map((item) => [
      item.id,
      { amount: item.amount, unit_price: item.unit_price, tax_rate: item.tax_rate },
    ]),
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
      tax_rate: Number(draft.value[item.id]!.tax_rate),
    })),
  )
}
</script>
