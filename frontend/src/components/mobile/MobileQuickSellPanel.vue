<template>
  <div v-if="open" class="rounded border p-3 flex flex-col gap-3" data-test="quick-sell-panel">
    <div class="flex items-center gap-2">
      <QuickSellBadge />
      <span class="text-sm text-muted">Přidejte zboží naskenováním skladové položky.</span>
    </div>

    <template v-if="!scanned">
      <ScanInput
        v-model:error="scanError"
        label="Skladová položka"
        :loading="finding"
        @scan="find"
      />
    </template>
    <template v-else>
      <div class="text-base font-semibold break-words" data-test="quick-sell-scanned">
        {{ scanned.title ?? scanned.code }}
      </div>
      <MobileAmountInput v-model="amount" :min="0" :step="1" />
      <div class="grid grid-cols-2 gap-2">
        <q-btn outline no-caps color="grey-7" label="Zrušit" class="touch-btn" @click="reset" />
        <q-btn
          unelevated
          no-caps
          color="primary"
          label="Přidat a vychystat"
          class="touch-btn"
          :loading="loading"
          :disable="!amount || amount <= 0"
          data-test="quick-sell-add"
          @click="add"
        />
      </div>
    </template>

    <q-btn
      unelevated
      no-caps
      color="positive"
      icon="sym_o_task_alt"
      label="Uzavřít"
      class="touch-btn"
      :loading="loading"
      data-test="quick-sell-close"
      @click="closeSale"
    />

    <div
      v-if="error"
      role="alert"
      class="rounded bg-red-1 text-negative p-3 text-base font-bold break-words"
      data-test="quick-sell-error"
    >
      {{ error }}
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesWarehouseFindCode,
  type CodeMatchSchema,
  type OutboundWarehouseOrderSchema,
} from '@/client'
import QuickSellBadge from '@/components/QuickSellBadge.vue'
import { useQuickSell } from '@/composables/use-quick-sell'
import { computed, ref } from 'vue'
import MobileAmountInput from './MobileAmountInput.vue'
import ScanInput from './ScanInput.vue'

/**
 * Quick sell (rychlý prodej) controls of a výdejka: scan a warehouse item to add it to the
 * order and pick it in one go, or close the sale. Failures are shown inline (Czech).
 */
const order = defineModel<OutboundWarehouseOrderSchema>('order', { required: true })

const emit = defineEmits<{ (e: 'closed'): void }>()

const { loading, error, close, addAndPick } = useQuickSell()

const scanned = ref<CodeMatchSchema | null>(null)
const amount = ref<number | null>(1)
const scanError = ref<string | null>(null)
const finding = ref(false)

const open = computed(
  () => order.value.is_quick && ['pending', 'started'].includes(order.value.state),
)

const reset = () => {
  scanned.value = null
  amount.value = 1
  error.value = null
}

const find = async (code: string) => {
  finding.value = true
  error.value = null
  try {
    const response = await warehouseApiRoutesWarehouseFindCode({ query: { code } })
    const matches = response.data?.data?.matches ?? []
    const item = matches.find((m) => m.entity_type === 'warehouse_item')
    if (!item) {
      scanError.value = `Kód „${code}“ není skladová položka`
      return
    }
    scanned.value = item
  } catch {
    scanError.value = 'Kód se nepodařilo vyhledat'
  } finally {
    finding.value = false
  }
}

const add = async () => {
  const itemId = Number(scanned.value?.identifier)
  if (!itemId || !amount.value) return
  const updated = await addAndPick(order.value.code, itemId, amount.value)
  if (updated) {
    order.value = updated
    reset()
  }
}

const closeSale = async () => {
  if (await close(order.value.order.code)) emit('closed')
}
</script>
