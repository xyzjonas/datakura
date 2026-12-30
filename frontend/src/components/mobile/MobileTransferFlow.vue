<template>
  <div class="flex flex-col gap-3 min-w-0 max-w-full" data-test="transfer-flow">
    <TransferStepper v-if="step !== 'done'" :steps="stepLabels" :current="stepIndex" />

    <!-- context of what is being moved -->
    <div
      v-if="contextTitle && step !== 'done'"
      class="rounded bg-blue-1 p-3 min-w-0"
      data-test="transfer-context"
    >
      <div class="text-lg font-bold break-words">{{ contextTitle }}</div>
      <div v-if="contextCode" class="text-sm text-muted break-all">{{ contextCode }}</div>
      <div class="flex flex-wrap gap-x-4 text-base mt-1">
        <span v-if="sourceCode"
          >Z: <b>{{ sourceCode }}</b></span
        >
        <span v-if="contextAmount !== null">
          Množství: <b>{{ contextAmount }} {{ unit }}</b>
        </span>
      </div>
    </div>

    <OtherLocationsList
      v-if="productCode && step !== 'item' && step !== 'done'"
      :product-code="productCode"
      :exclude-location-code="sourceCode"
      :batch-id="batchId"
    />

    <ScanInput
      v-if="step === 'item'"
      v-model:error="error"
      label="Čárový kód položky"
      :loading="busy"
      @scan="onItemScan"
    />

    <ScanInput
      v-else-if="step === 'source'"
      v-model:error="error"
      label="Aktuální místo (kód)"
      :loading="busy"
      @scan="onSourceScan"
    />

    <template v-else-if="step === 'choose'">
      <div class="text-base font-semibold">Vyberte položku na místě {{ sourceCode }}</div>
      <q-btn
        v-for="candidate in atSource"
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

    <template v-else-if="step === 'amount'">
      <div class="text-base font-semibold">Množství k přesunu</div>
      <MobileAmountInput v-model="amount" :max="maxAmount" :unit="unit" />
      <q-btn
        unelevated
        color="primary"
        label="Potvrdit množství"
        class="touch-btn"
        :disable="!!amountError"
        data-test="amount-confirm"
        @click="confirmAmount"
      />
    </template>

    <ScanInput
      v-else-if="step === 'destination'"
      v-model:error="error"
      label="Cílové místo (kód)"
      :loading="busy"
      @scan="onDestinationScan"
    />

    <div
      v-else-if="step === 'done'"
      class="flex flex-col items-center gap-3 text-center py-4"
      data-test="transfer-done"
    >
      <q-icon name="sym_o_check_circle" size="96px" color="positive" />
      <div class="text-xl font-bold text-positive">Přesun hotov</div>
      <div class="text-base break-words max-w-full">{{ summary }}</div>
      <q-btn
        unelevated
        color="positive"
        label="Další přesun"
        class="touch-btn"
        data-test="next-transfer"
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
      data-test="transfer-reset"
      @click="reset"
    />
  </div>
</template>

<script setup lang="ts">
import {
  type WarehouseItemSchema,
  warehouseApiRoutesProductGetProductWarehouseInfo,
  warehouseApiRoutesWarehouseCreateMovement,
  warehouseApiRoutesWarehouseGetWarehouseLocations,
} from '@/client'
import { useBarcodeLookup } from '@/composables/use-barcode-lookup'
import { locationMatchesCode, sameCode } from '@/utils/scan-classifier'
import {
  classifyTransferScan,
  itemsAtLocation,
  validateTransferAmount,
} from '@/utils/transfer-flow'
import { computed, ref } from 'vue'
import OtherLocationsList from '@/components/movement/OtherLocationsList.vue'
import MobileAmountInput from './MobileAmountInput.vue'
import ScanInput from './ScanInput.vue'
import TransferStepper from './TransferStepper.vue'

type Step = 'item' | 'source' | 'choose' | 'amount' | 'destination' | 'done'

const { lookup } = useBarcodeLookup()

const step = ref<Step>('item')
const error = ref<string | null>(null)
const busy = ref(false)

const unique = ref(false)
const candidates = ref<WarehouseItemSchema[]>([])
const atSource = ref<WarehouseItemSchema[]>([])
const selected = ref<WarehouseItemSchema | null>(null)
const label = ref('')
const productCode = ref<string | null>(null)
const sourceCode = ref<string | null>(null)
const amount = ref<number | null>(null)
const destinationCode = ref<string | null>(null)

const batchId = computed(() => {
  const ids = new Set(
    (selected.value ? [selected.value] : candidates.value).map((i) => i.batch?.id),
  )
  const [only] = [...ids]
  return ids.size === 1 && only != null ? only : null
})

const stepLabels = computed(() =>
  unique.value ? ['Položka', 'Cíl'] : ['Položka', 'Zdroj', 'Množství', 'Cíl'],
)
const stepIndex = computed(() => {
  if (step.value === 'item') return 0
  if (unique.value) return 1
  if (step.value === 'source' || step.value === 'choose') return 1
  return step.value === 'amount' ? 2 : 3
})

const unit = computed(() => selected.value?.unit_of_measure ?? candidates.value[0]?.unit_of_measure)
const maxAmount = computed(() => selected.value?.amount ?? 0)
const amountError = computed(() => validateTransferAmount(amount.value, maxAmount.value))

const contextTitle = computed(() => label.value)
const contextCode = computed(() => productCode.value)
const contextAmount = computed(() => {
  if (unique.value) return selected.value?.amount ?? null
  return step.value === 'destination' ? amount.value : null
})

const summary = computed(() => {
  const qty = unique.value ? selected.value?.amount : amount.value
  return `${label.value} (${qty} ${unit.value ?? ''}) ${sourceCode.value} → ${destinationCode.value}`
})

const chooseLabel = (item: WarehouseItemSchema) =>
  [item.batch?.primary_barcode?.code, item.package?.type, `${item.amount} ${item.unit_of_measure}`]
    .filter(Boolean)
    .join(' · ')

const reset = () => {
  step.value = 'item'
  error.value = null
  busy.value = false
  unique.value = false
  candidates.value = []
  atSource.value = []
  selected.value = null
  label.value = ''
  productCode.value = null
  sourceCode.value = null
  amount.value = null
  destinationCode.value = null
}

const loadProductStock = async (code: string) => {
  const res = await warehouseApiRoutesProductGetProductWarehouseInfo({
    path: { product_code: code },
  })
  return (res.data?.data ?? []).flatMap((wh) => wh.locations.flatMap((loc) => loc.items))
}

const onItemScan = async (code: string) => {
  busy.value = true
  try {
    const result = await lookup(code)
    const scan = classifyTransferScan(result)
    if (scan.kind === 'unknown') {
      error.value = `Kód '${code}' nebyl nalezen`
      return
    }
    if (scan.kind === 'location') {
      error.value = 'Naskenujte položku, ne skladové místo'
      return
    }
    if (scan.kind === 'unique') {
      unique.value = true
      selected.value = scan.item
      candidates.value = [scan.item]
      label.value = scan.item.product.name
      productCode.value = scan.item.product.code
      sourceCode.value = scan.item.location?.code ?? null
      step.value = 'destination'
      return
    }
    let items = scan.items
    if (items.length === 0 && scan.product) items = await loadProductStock(scan.product.code)
    items = items.filter((i) => i.location)
    if (items.length === 0) {
      error.value = 'Tato položka není skladem'
      return
    }
    unique.value = false
    candidates.value = items
    label.value = scan.label
    productCode.value = scan.product?.code ?? null
    step.value = 'source'
  } catch {
    error.value = 'Vyhledání kódu se nezdařilo'
  } finally {
    busy.value = false
  }
}

const selectItem = (item: WarehouseItemSchema) => {
  selected.value = item
  amount.value = null
  step.value = 'amount'
}

const onSourceScan = async (code: string) => {
  busy.value = true
  try {
    let locationCode = code
    if (itemsAtLocation(candidates.value, code).length === 0) {
      // the scanned barcode may differ from the location code
      const result = await lookup(code)
      if (result?.entity_type === 'location' && result.location) locationCode = result.location.code
    }
    const here = itemsAtLocation(candidates.value, locationCode)
    if (here.length === 0) {
      error.value = `Na místě '${code}' nejsou zásoby této položky`
      return
    }
    sourceCode.value = here[0].location?.code ?? locationCode
    atSource.value = here
    if (here.length === 1) selectItem(here[0])
    else step.value = 'choose'
  } catch {
    error.value = 'Vyhledání místa se nezdařilo'
  } finally {
    busy.value = false
  }
}

const confirmAmount = () => {
  if (amountError.value) return
  step.value = 'destination'
}

const resolveLocation = async (code: string): Promise<string | null> => {
  const result = await lookup(code)
  if (result?.entity_type === 'location' && result.location) return result.location.code
  const res = await warehouseApiRoutesWarehouseGetWarehouseLocations({
    query: { search_term: code, page_size: 10 },
  })
  return (res.data?.data ?? []).find((l) => locationMatchesCode(l, code))?.code ?? null
}

const onDestinationScan = async (code: string) => {
  const item = selected.value
  if (!item) return
  busy.value = true
  try {
    const target = await resolveLocation(code)
    if (!target) {
      error.value = `Místo '${code}' nenalezeno`
      return
    }
    if (sameCode(target, sourceCode.value)) {
      error.value = 'Cílové místo je stejné jako zdrojové'
      return
    }
    const body: { item_id: number; location_to_code: string; amount?: number } = {
      item_id: item.id,
      location_to_code: target,
    }
    if (!unique.value && amount.value !== null) body.amount = amount.value
    const res = await warehouseApiRoutesWarehouseCreateMovement({ body })
    if (!res.response.ok) {
      const err = res.error as { error?: { exception?: string } } | undefined
      error.value = err?.error?.exception ?? res.response.statusText ?? 'Přesun se nezdařil'
      return
    }
    destinationCode.value = target
    step.value = 'done'
  } catch {
    error.value = 'Přesun se nezdařil'
  } finally {
    busy.value = false
  }
}
</script>
