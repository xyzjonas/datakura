<template>
  <div class="flex flex-col gap-3 min-w-0 max-w-full" data-test="adjust-flow">
    <TransferStepper v-if="step !== 'done'" :steps="stepLabels" :current="stepIndex" />

    <div
      v-if="selected && step !== 'done'"
      class="rounded bg-blue-1 p-3 min-w-0"
      data-test="adjust-context"
    >
      <div class="text-lg font-bold break-words">{{ selected.product.name }}</div>
      <div class="text-sm text-muted break-all">{{ selected.product.code }}</div>
      <div class="flex flex-wrap gap-x-4 text-base mt-1">
        <span v-if="selected.location"
          >Místo: <b>{{ selected.location.code }}</b></span
        >
        <span>
          V systému: <b>{{ selected.amount }} {{ selected.unit_of_measure }}</b>
        </span>
      </div>
    </div>

    <ScanInput
      v-if="step === 'item'"
      v-model:error="error"
      label="Čárový kód položky"
      :loading="busy"
      @scan="onItemScan"
    />

    <template v-else-if="step === 'choose'">
      <div class="text-base font-semibold">Vyberte položku</div>
      <q-btn
        v-for="candidate in candidates"
        :key="candidate.id"
        unelevated
        no-caps
        color="primary"
        outline
        class="touch-btn"
        :label="chooseLabel(candidate)"
        data-test="choose-item"
        @click="selectItem(candidate)"
      />
    </template>

    <template v-else-if="step === 'count'">
      <div class="text-base font-semibold">Napočítané množství</div>
      <MobileAmountInput v-model="counted" :min="0" allow-min :unit="selected?.unit_of_measure" />
      <div v-if="delta !== null" class="text-lg" data-test="adjust-delta">
        Rozdíl:
        <b :class="delta < 0 ? 'text-negative' : 'text-positive'">
          {{ delta > 0 ? '+' : '' }}{{ delta }} {{ selected?.unit_of_measure }}
        </b>
      </div>
      <div v-if="error" class="text-negative text-base font-bold" data-test="adjust-error">
        {{ error }}
      </div>
      <q-btn
        unelevated
        color="primary"
        label="Uložit korekci"
        class="touch-btn"
        :disable="!delta || counted === null || counted < 0"
        :loading="busy"
        data-test="adjust-confirm"
        @click="confirm"
      />
    </template>

    <div
      v-else-if="step === 'done' && result"
      class="flex flex-col items-center gap-3 text-center py-4"
      data-test="adjust-done"
    >
      <q-icon
        :name="result.status === 'confirmed' ? 'sym_o_check_circle' : 'sym_o_hourglass_top'"
        size="96px"
        :color="result.status === 'confirmed' ? 'positive' : 'warning'"
      />
      <div class="text-xl font-bold">
        {{ result.status === 'confirmed' ? 'Korekce provedena' : 'Čeká na schválení' }}
      </div>
      <div class="text-base break-words max-w-full">
        {{ result.product_name }}: {{ Number(result.delta) > 0 ? '+' : ''
        }}{{ parseFloat(result.delta) }}
        {{ result.unit_of_measure }}
      </div>
      <q-btn
        unelevated
        color="positive"
        label="Další korekce"
        class="touch-btn"
        data-test="next-adjust"
        @click="reset"
      />
    </div>

    <q-btn
      v-if="step !== 'item' && step !== 'done'"
      flat
      no-caps
      color="grey-8"
      icon="sym_o_restart_alt"
      label="Zrušit / od začátku"
      class="touch-btn"
      data-test="adjust-reset"
      @click="reset"
    />
  </div>
</template>

<script setup lang="ts">
import {
  type StockAdjustmentSchema,
  type WarehouseItemSchema,
  warehouseApiRoutesProductGetProductWarehouseInfo,
} from '@/client'
import { useBarcodeLookup } from '@/composables/use-barcode-lookup'
import { adjustmentDelta, submitStockAdjustment } from '@/composables/use-stock-adjustment'
import { classifyTransferScan } from '@/utils/transfer-flow'
import { computed, ref } from 'vue'
import MobileAmountInput from './MobileAmountInput.vue'
import ScanInput from './ScanInput.vue'
import TransferStepper from './TransferStepper.vue'

type Step = 'item' | 'choose' | 'count' | 'done'

const { lookup } = useBarcodeLookup()

const step = ref<Step>('item')
const error = ref<string | null>(null)
const busy = ref(false)
const candidates = ref<WarehouseItemSchema[]>([])
const selected = ref<WarehouseItemSchema | null>(null)
const counted = ref<number | null>(null)
const result = ref<StockAdjustmentSchema | null>(null)

const stepLabels = ['Položka', 'Počet']
const stepIndex = computed(() => (step.value === 'count' ? 1 : 0))

const delta = computed(() => {
  if (!selected.value || counted.value === null || Number.isNaN(Number(counted.value))) return null
  return adjustmentDelta(Number(counted.value), selected.value.amount)
})

const chooseLabel = (item: WarehouseItemSchema) =>
  [
    item.location?.code,
    item.batch?.primary_barcode?.code,
    item.package?.type,
    `${item.amount} ${item.unit_of_measure}`,
  ]
    .filter(Boolean)
    .join(' · ')

const reset = () => {
  step.value = 'item'
  error.value = null
  busy.value = false
  candidates.value = []
  selected.value = null
  counted.value = null
  result.value = null
}

const loadProductStock = async (code: string) => {
  const res = await warehouseApiRoutesProductGetProductWarehouseInfo({
    path: { product_code: code },
  })
  return (res.data?.data ?? []).flatMap((wh) => wh.locations.flatMap((loc) => loc.items))
}

const selectItem = (item: WarehouseItemSchema) => {
  selected.value = item
  counted.value = item.amount
  error.value = null
  step.value = 'count'
}

const onItemScan = async (code: string) => {
  busy.value = true
  try {
    const scan = classifyTransferScan(await lookup(code))
    if (scan.kind === 'unknown') {
      error.value = `Kód '${code}' nebyl nalezen`
      return
    }
    if (scan.kind === 'location') {
      error.value = 'Naskenujte položku, ne skladové místo'
      return
    }
    if (scan.kind === 'unique') {
      selectItem(scan.item)
      return
    }
    let items = scan.items
    if (items.length === 0 && scan.product) items = await loadProductStock(scan.product.code)
    if (items.length === 0) {
      error.value = 'Tato položka není skladem'
      return
    }
    if (items.length === 1) {
      selectItem(items[0])
      return
    }
    candidates.value = items
    step.value = 'choose'
  } catch {
    error.value = 'Vyhledání kódu se nezdařilo'
  } finally {
    busy.value = false
  }
}

const confirm = async () => {
  const item = selected.value
  if (!item || !delta.value) return
  busy.value = true
  error.value = null
  try {
    const res = await submitStockAdjustment(item.id, delta.value)
    if (!res.ok) {
      error.value = res.message
      return
    }
    result.value = res.adjustment
    step.value = 'done'
  } catch {
    error.value = 'Korekci se nepodařilo uložit'
  } finally {
    busy.value = false
  }
}
</script>
