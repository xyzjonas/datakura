<template>
  <q-dialog v-model="showDialog" position="bottom">
    <q-card class="w-full">
      <q-form class="p-4 flex flex-col gap-3" @submit="submit">
        <div class="w-full flex justify-between items-center">
          <span class="text-2xl uppercase">Nastavit cenu</span>
          <q-btn flat round icon="close" v-close-popup />
        </div>
        <div class="text-sm text-muted">
          {{ item.in_product.name }} → {{ item.out_product.name }}
        </div>
        <q-input
          v-model="addedPrice"
          outlined
          type="number"
          min="0"
          step="any"
          label="Cena dodavatele (celkem za položku)"
          hint="Doplatek za zpracování, 0 je platná hodnota"
          data-test="added-price"
          :rules="[rules.notEmpty, rules.atLeastZero]"
        />
        <div class="flex flex-col gap-1 text-sm">
          <div v-if="hasOverride" class="flex justify-between" data-test="override-price">
            <span class="text-muted">Výstupní jednotková cena (celkem)</span>
            <span class="tabular-nums">{{ formatCurrency(baseTotal) }}</span>
          </div>
          <div v-else class="flex justify-between" data-test="issue-price">
            <span class="text-muted">Cena výdejky (vstup)</span>
            <span class="tabular-nums">{{ formatCurrency(item.issue_price) }}</span>
          </div>
          <div class="flex justify-between font-bold" data-test="receipt-total">
            <span>Celkem na příjemce</span>
            <span class="tabular-nums">{{ formatCurrency(receiptTotal) }}</span>
          </div>
        </div>
        <q-btn type="submit" unelevated color="primary" label="uložit" class="h-[3rem]" />
      </q-form>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import type { ManufacturingOrderItemSchema } from '@/client'
import { formatCurrency } from '@/utils/format-number'
import { rules } from '@/utils/rules'
import { computed, ref, watch } from 'vue'

const props = defineProps<{ item: ManufacturingOrderItemSchema }>()
const showDialog = defineModel<boolean>('show', { default: false })
const emit = defineEmits<{ (e: 'save', price: number): void }>()

const addedPrice = ref<string | number>('')

watch(
  () => [showDialog.value, props.item],
  () => {
    if (showDialog.value) addedPrice.value = props.item.added_price ?? ''
  },
  { immediate: true },
)

const parsed = computed(() => (addedPrice.value === '' ? null : Number(addedPrice.value)))
// an output unit price override replaces the input cost as the base of the receipt value
const hasOverride = computed(() => props.item.out_unit_price != null)
const baseTotal = computed(() =>
  hasOverride.value
    ? (props.item.out_unit_price ?? 0) * props.item.out_amount
    : (props.item.issue_price ?? 0),
)
const receiptTotal = computed(() => baseTotal.value + (parsed.value ?? 0))

const submit = () => {
  if (parsed.value === null || Number.isNaN(parsed.value) || parsed.value < 0) return
  emit('save', parsed.value)
}
</script>
