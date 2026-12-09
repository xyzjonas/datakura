<template>
  <MobileFlowDialog
    v-model:show="show"
    :title="step === 'amount' ? 'Množství k naskladnění' : 'Naskladnit'"
    :subtitle="item.product.name"
    :back="step === 'amount'"
    :loading="submitting"
    @back="backToScan"
  >
    <div class="rounded bg-blue-1 p-3 flex flex-col gap-1 min-w-0" data-test="putaway-item">
      <div class="text-lg font-bold break-words">{{ item.product.name }}</div>
      <div class="text-xs text-muted break-all">{{ item.product.code }}</div>
      <div class="flex items-center gap-2 flex-wrap mt-1">
        <span class="text-2xl font-bold text-primary">{{ itemAmount }}</span>
        <span class="text-base text-gray-6">{{ item.unit_of_measure }}</span>
        <TrackingLevelBadge :level="item.tracking_level" />
      </div>
    </div>

    <template v-if="step === 'scan-location'">
      <ScanInput
        ref="scanRef"
        v-model:error="scanError"
        label="Naskenujte skladové místo"
        :loading="resolving"
        @scan="onLocationScan"
      />

      <div class="text-sm text-gray-5 uppercase tracking-wide">Kde už zboží je</div>
      <div v-if="loadingLocations" class="text-muted">Načítám…</div>
      <div v-else-if="groups.length === 0" class="text-muted" data-test="putaway-no-locations">
        Zboží zatím není nikde naskladněno.
      </div>
      <div v-else class="flex flex-col gap-2" data-test="putaway-locations">
        <div
          v-for="group in groups"
          :key="group.code"
          class="flex items-center gap-2 rounded border p-2 min-w-0"
        >
          <q-icon name="sym_o_shelves" color="primary" size="28px" class="flex-none" />
          <div class="min-w-0 flex-1">
            <div class="text-base font-bold truncate">
              {{ group.code }}
              <q-icon
                v-if="group.isPutaway"
                name="sym_o_crop_free"
                size="16px"
                class="text-muted"
                data-test="putaway-receiving-marker"
              />
            </div>
            <div class="text-xs text-muted truncate">{{ group.warehouseName }}</div>
          </div>
          <div class="text-base font-semibold flex-none">
            {{ group.totalAmount }} {{ group.unit }}
          </div>
        </div>
      </div>
    </template>

    <template v-else>
      <div class="rounded bg-positive-1 p-3 flex items-center gap-2 min-w-0">
        <q-icon name="sym_o_shelves" color="positive" size="28px" class="flex-none" />
        <div class="min-w-0">
          <div class="text-xs text-muted">Cílové místo</div>
          <div class="text-lg font-bold break-all" data-test="putaway-target">{{ target }}</div>
        </div>
      </div>
      <MobileAmountInput
        v-model="amount"
        :max="itemAmount"
        :suggested="itemAmount"
        :unit="item.unit_of_measure"
        :step="amountStep"
      />
      <div v-if="amountError" class="text-negative font-bold" data-test="putaway-error">
        {{ amountError }}
      </div>
    </template>

    <template v-if="step === 'amount'" #footer>
      <q-btn
        unelevated
        color="primary"
        size="lg"
        class="touch-btn"
        icon="sym_o_check"
        label="Potvrdit naskladnění"
        :disable="!isAmountValid"
        :loading="submitting"
        data-test="putaway-confirm"
        @click="confirmAmount"
      />
    </template>
  </MobileFlowDialog>
</template>

<script setup lang="ts">
import {
  type InboundWarehouseOrderItemSchema,
  type InboundWarehouseOrderSchema,
  type WarehouseLocationSchema,
  type WarehouseLocationStockSchema,
  warehouseApiRoutesWarehouseGetWarehouseLocations,
  warehouseApiRoutesWarehousePutawayInboundWarehouseOrderItem,
} from '@/client'
import { useApi } from '@/composables/use-api'
import { useBarcodeLookup } from '@/composables/use-barcode-lookup'
import { isSerialized, locationMatchesCode } from '@/utils/scan-classifier'
import { useQuasar } from 'quasar'
import { computed, nextTick, ref, watch } from 'vue'
import TrackingLevelBadge from '../warehouse/TrackingLevelBadge.vue'
import MobileAmountInput from './MobileAmountInput.vue'
import MobileFlowDialog from './MobileFlowDialog.vue'
import ScanInput from './ScanInput.vue'

type Step = 'scan-location' | 'amount'

const props = defineProps<{
  warehouseOrderCode: string
  item: InboundWarehouseOrderItemSchema
}>()

const emit = defineEmits<{ (e: 'moved', order: InboundWarehouseOrderSchema): void }>()

const show = defineModel<boolean>('show', { default: false })

const $q = useQuasar()
const { onResponse } = useApi()
const { lookup } = useBarcodeLookup()

const step = ref<Step>('scan-location')
const scanError = ref<string | null>(null)
const scanRef = ref<{ focus: () => void } | null>(null)
const resolving = ref(false)
const submitting = ref(false)
const target = ref<string | null>(null)
const amount = ref<number | null>(null)
const amountError = ref<string | null>(null)
const loadingLocations = ref(false)
const existing = ref<WarehouseLocationStockSchema[]>([])

const itemAmount = computed(() => Number(props.item.amount))
const serialized = computed(() => isSerialized(props.item.tracking_level))
const amountStep = computed(() => (props.item.unit_of_measure === 'KS' ? 1 : 0.1))
// same source as the desktop dialog: ALL locations holding the product (incl. receiving ones)
const groups = computed(() =>
  existing.value
    .map((loc) => ({
      code: loc.code,
      warehouseName: loc.warehouse_name,
      isPutaway: loc.is_putaway,
      totalAmount: loc.stock_amount ?? 0,
      unit: loc.unit_of_measure ?? props.item.unit_of_measure,
    }))
    .sort((a, b) => b.totalAmount - a.totalAmount),
)

const isAmountValid = computed(
  () => amount.value !== null && amount.value > 0 && amount.value <= itemAmount.value,
)

const loadExisting = async () => {
  loadingLocations.value = true
  try {
    const data = onResponse(
      await warehouseApiRoutesWarehouseGetWarehouseLocations({
        query: { stock_product_code: props.item.product.code, page_size: 200 },
      }),
    )
    existing.value = data?.data ?? []
  } finally {
    loadingLocations.value = false
  }
}

const reset = () => {
  step.value = 'scan-location'
  scanError.value = null
  target.value = null
  amount.value = null
  amountError.value = null
}

// immediate: the parent mounts this flow (v-if) with `show` already true, so a plain watch never fires
watch(
  show,
  (opened) => {
    if (!opened) return
    reset()
    void loadExisting()
    // the location scan is the first step: ready for the beep without touching the screen
    setTimeout(() => scanRef.value?.focus(), 350)
  },
  { immediate: true },
)

const backToScan = () => {
  reset()
  void nextTick(() => scanRef.value?.focus())
}

/** Resolves a scanned code to a location, null when it is not a (known) location. */
const resolveLocation = async (code: string): Promise<WarehouseLocationSchema | null> => {
  const result = await lookup(code)
  if (result?.found) {
    return result.entity_type === 'location' ? (result.location ?? null) : null
  }
  const res = await warehouseApiRoutesWarehouseGetWarehouseLocations({
    query: { search_term: code, page_size: 10 },
  })
  return (res.data?.data ?? []).find((l) => locationMatchesCode(l, code)) ?? null
}

const onLocationScan = async (code: string) => {
  resolving.value = true
  try {
    const location = await resolveLocation(code)
    if (!location) {
      scanError.value = `„${code}“ není skladové místo`
      return
    }
    if (location.is_putaway) {
      scanError.value = `Místo ${location.code} je příjmové - naskenujte cílové skladové místo`
      return
    }
    target.value = location.code
    if (serialized.value) {
      await submit()
    } else {
      amount.value = itemAmount.value
      step.value = 'amount'
    }
  } finally {
    resolving.value = false
  }
}

const confirmAmount = async () => {
  if (!isAmountValid.value) return
  await submit(amount.value as number)
}

const submit = async (partial?: number) => {
  if (!target.value || !props.item.warehouse_item_id) return
  const isPartial = partial !== undefined && partial < itemAmount.value
  submitting.value = true
  try {
    const data = onResponse(
      await warehouseApiRoutesWarehousePutawayInboundWarehouseOrderItem({
        path: { code: props.warehouseOrderCode, item_id: props.item.warehouse_item_id },
        body: {
          new_location_code: target.value,
          ...(isPartial ? { amount: String(partial) } : {}),
        },
      }),
    )
    if (!data?.data) {
      const message = 'Naskladnění se nezdařilo'
      if (step.value === 'amount') amountError.value = message
      else scanError.value = message
      return
    }
    $q.notify({
      type: 'positive',
      message: 'Položka naskladněna',
      caption: `${props.item.product.name} → ${target.value}`,
    })
    emit('moved', data.data)
    show.value = false
  } finally {
    submitting.value = false
  }
}
</script>
