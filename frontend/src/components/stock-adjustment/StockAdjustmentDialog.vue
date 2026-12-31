<template>
  <q-dialog v-model="show" position="bottom">
    <q-card class="w-full">
      <q-card-section class="flex items-center justify-between pb-0">
        <div class="text-base font-semibold">Korekce zásob</div>
        <q-btn icon="sym_o_close" flat round dense v-close-popup />
      </q-card-section>

      <q-card-section v-if="!result" class="flex flex-col gap-3">
        <div class="text-sm text-muted">
          Aktuálně v systému: <b>{{ currentAmount }} {{ unit }}</b>
        </div>
        <q-input
          v-model.number="counted"
          type="number"
          outlined
          min="0"
          label="Napočítané množství"
          :suffix="unit"
          :error="!!error"
          :error-message="error ?? undefined"
          data-test="counted-input"
        />
        <div v-if="delta !== null" class="text-base" data-test="delta">
          Rozdíl:
          <b :class="delta < 0 ? 'text-negative' : 'text-positive'">
            {{ delta > 0 ? '+' : '' }}{{ delta }} {{ unit }}
          </b>
        </div>
        <q-input v-model="note" outlined autogrow label="Poznámka" data-test="note-input" />
        <div class="flex justify-end">
          <q-btn
            unelevated
            color="primary"
            label="Uložit korekci"
            :disable="!delta"
            :loading="saving"
            data-test="adjust-submit"
            @click="submit"
          />
        </div>
      </q-card-section>

      <q-card-section v-else>
        <EmptyPanel
          class="flex flex-col py-5"
          :class="result.status === 'confirmed' ? 'text-positive' : 'text-warning'"
          :icon="result.status === 'confirmed' ? 'sym_o_check_circle' : 'sym_o_hourglass_top'"
          :text="
            result.status === 'confirmed' ? 'Korekce byla provedena.' : 'Korekce čeká na schválení.'
          "
        >
          <q-btn unelevated color="primary" label="Zavřít" v-close-popup />
        </EmptyPanel>
      </q-card-section>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import type { StockAdjustmentSchema } from '@/client'
import EmptyPanel from '@/components/EmptyPanel.vue'
import { adjustmentDelta, submitStockAdjustment } from '@/composables/use-stock-adjustment'
import { computed, ref, watch } from 'vue'

const show = defineModel<boolean>({ default: false })

const props = defineProps<{ itemId: number; currentAmount: number; unit?: string }>()
const emit = defineEmits<{ (e: 'saved', adjustment: StockAdjustmentSchema): void }>()

const counted = ref<number | null>(null)
const note = ref('')
const saving = ref(false)
const error = ref<string | null>(null)
const result = ref<StockAdjustmentSchema | null>(null)

watch(show, (open) => {
  if (!open) return
  counted.value = props.currentAmount
  note.value = ''
  error.value = null
  result.value = null
})

const delta = computed(() => {
  if (counted.value === null || Number.isNaN(Number(counted.value))) return null
  if (counted.value < 0) return null
  return adjustmentDelta(Number(counted.value), props.currentAmount)
})

const submit = async () => {
  if (!delta.value) return
  saving.value = true
  error.value = null
  try {
    const res = await submitStockAdjustment(props.itemId, delta.value, note.value)
    if (!res.ok) {
      error.value = res.message
      return
    }
    result.value = res.adjustment
    emit('saved', res.adjustment)
  } finally {
    saving.value = false
  }
}
</script>
