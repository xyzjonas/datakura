<template>
  <MobileFlowDialog
    v-model:show="show"
    :title="step === 'scan' ? 'Vychystat položku' : stepTitle"
    :subtitle="item.product.name"
    :back="step !== 'scan'"
    :loading="loadingSuggestions || assigning"
    @back="resetToScan"
  >
    <template #header-side>
      <q-btn
        v-if="labelItem?.primary_barcode && item.id !== undefined"
        flat
        round
        size="lg"
        icon="sym_o_print"
        aria-label="Vytisknout štítek"
        data-test="print-label"
        @click="printLabel"
      />
    </template>

    <!-- requested -->
    <div class="rounded-xl bg-primary-1 p-3 min-w-0" data-test="requested">
      <div class="text-xs text-gray-6 uppercase">Potřebné množství</div>
      <div class="flex items-baseline gap-2 flex-wrap">
        <span class="text-4xl font-bold text-primary">{{ Number(item.amount) }}</span>
        <span class="text-lg text-gray-6">{{ item.unit_of_measure }}</span>
      </div>
      <div class="font-semibold text-base break-words">{{ item.product.name }}</div>
      <div class="text-xs text-muted break-all">{{ item.product.code }}</div>
      <div
        v-if="
          item.desired_package_type_name || item.desired_batch_code || item.required_origin_country
        "
        class="flex flex-wrap gap-2 mt-2"
      >
        <PackageTypeBadge
          v-if="item.desired_package_type_name"
          :package-type="item.desired_package_type_name"
        />
        <BatchCertificationBadges
          v-if="item.desired_batch_code"
          :batch-code="item.desired_batch_code"
          :certification="item.desired_batch_certification"
        />
        <CountryBadge :code="item.required_origin_country" tooltip="Požadovaná země původu" />
      </div>
    </div>

    <!-- STEP: scan the product -->
    <template v-if="step === 'scan'">
      <ScanInput
        ref="scanRef"
        v-model:error="error"
        label="Naskenujte položku"
        :loading="lookupLoading"
        @scan="onItemScan"
      />

      <div class="text-sm text-gray-6 uppercase">Dostupné lokace</div>
      <div class="flex flex-col gap-2" data-test="locations">
        <div
          v-for="loc in locations"
          :key="loc.code"
          :class="[
            'rounded border p-2 flex items-center gap-2 min-w-0',
            loc.certifiedCodes.length && !certifiedRequested ? 'bg-red-1' : '',
          ]"
          :data-test="
            loc.certifiedCodes.length && !certifiedRequested ? 'certified-location' : 'location'
          "
        >
          <q-icon name="sym_o_shelves" color="primary" size="28px" class="flex-none" />
          <div class="min-w-0 flex-1">
            <div class="text-base font-bold truncate">{{ loc.code }}</div>
            <div class="text-xs text-muted truncate">{{ loc.warehouseName }}</div>
            <div
              v-if="loc.certifiedCodes.length && !certifiedRequested"
              class="text-xs text-negative"
            >
              certifikované: {{ loc.certifiedCodes.join(', ') }}
            </div>
          </div>
          <div
            :class="[
              'text-lg font-bold flex-none',
              loc.totalAmount >= Number(item.amount) ? 'text-positive' : 'text-warning',
            ]"
          >
            {{ loc.totalAmount }} {{ loc.unit }}
          </div>
        </div>
        <div v-if="!loadingSuggestions && locations.length === 0" class="text-base text-muted">
          Žádné dostupné položky.
        </div>
      </div>
    </template>

    <!-- STEP: serialized confirmation (unpack / certification) -->
    <template v-else-if="step === 'confirm-serialized' && serializedItem">
      <div class="rounded-xl bg-positive-1 p-3 min-w-0" data-test="serialized-found">
        <div class="flex items-center gap-2">
          <q-icon name="sym_o_check_circle" color="positive" size="32px" />
          <span class="text-lg font-bold">Položka nalezena</span>
        </div>
        <div class="text-base break-words">{{ serializedItem.product.name }}</div>
        <div class="text-sm text-muted">Lokace: {{ serializedItem.location?.code ?? '—' }}</div>
        <div class="text-sm text-muted">
          V balení: {{ serializedItem.amount }} {{ serializedItem.unit_of_measure }}
        </div>
      </div>

      <div
        v-if="isPartialSerialized"
        class="rounded-xl border-2 border-warning bg-orange-1 p-3"
        data-test="unpack-prompt"
      >
        <div class="flex items-center gap-2 font-bold text-base">
          <q-icon name="sym_o_package_2" size="28px" />
          Rozbalit balení
        </div>
        <div class="text-lg mt-1">
          Odebrat <strong>{{ requestedAmount }}</strong> z
          <strong>{{ serializedItem.amount }}</strong> {{ serializedItem.unit_of_measure }}
        </div>
      </div>

      <UnrequestedCertificationWarning
        v-if="unrequestedCertification"
        v-model="certificationAck"
        :code="unrequestedCertification"
      />
    </template>

    <!-- STEP: scan location (bulk goods) -->
    <template v-else-if="step === 'scan-location'">
      <div class="rounded-xl bg-blue-1 p-3 text-base">
        Zboží bez sledování – naskenujte <strong>lokaci</strong>, na které stojíte.
      </div>
      <ScanInput
        ref="scanRef"
        v-model:error="error"
        label="Naskenujte lokaci"
        :loading="lookupLoading"
        @scan="onLocationScan"
      />
      <div class="flex flex-col gap-2">
        <button
          v-for="loc in bulkLocations"
          :key="loc.code"
          type="button"
          class="rounded border p-3 flex items-center gap-2 text-left bg-transparent min-w-0"
          data-test="location-choice"
          @click="selectLocation(loc.code)"
        >
          <q-icon name="sym_o_shelves" color="primary" size="28px" class="flex-none" />
          <span class="flex-1 min-w-0 text-base font-bold truncate">{{ loc.code }}</span>
          <span class="flex-none text-base font-bold">{{ loc.totalAmount }} {{ loc.unit }}</span>
        </button>
      </div>
    </template>

    <!-- STEP: amount (bulk goods) -->
    <template v-else-if="step === 'amount'">
      <div class="rounded-xl bg-blue-1 p-3 min-w-0">
        <div class="text-sm text-muted">Lokace</div>
        <div class="text-xl font-bold break-all">{{ selectedLocation }}</div>
        <div class="text-base">
          Dostupné: <strong>{{ maxAtLocation }}</strong> {{ item.unit_of_measure }}
        </div>
        <div v-if="maxAtLocation < Number(item.amount)" class="text-base text-warning font-bold">
          Částečné splnění: chybí {{ Number(item.amount) - maxAtLocation }}
          {{ item.unit_of_measure }}
        </div>
      </div>
      <MobileAmountInput
        v-model="pickAmount"
        :max="maxPickAmount"
        :suggested="Math.min(Number(item.amount), maxAtLocation)"
        :unit="item.unit_of_measure"
      />
      <UnrequestedCertificationWarning
        v-if="unrequestedCertification"
        v-model="certificationAck"
        :code="unrequestedCertification"
      />
    </template>

    <template v-if="step !== 'scan'" #footer>
      <q-btn
        v-if="step === 'confirm-serialized'"
        unelevated
        color="primary"
        icon="sym_o_check"
        class="touch-btn"
        :label="isPartialSerialized ? 'Rozbalit a potvrdit' : 'Potvrdit výběr'"
        :disable="certificationBlocked"
        :loading="assigning"
        data-test="confirm-serialized"
        @click="confirmSerialized"
      />
      <q-btn
        v-else-if="step === 'amount'"
        unelevated
        color="primary"
        icon="sym_o_check"
        class="touch-btn"
        label="Potvrdit výběr"
        :disable="!isAmountValid || certificationBlocked"
        :loading="assigning"
        data-test="confirm-bulk"
        @click="confirmBulk"
      />
      <q-btn
        flat
        color="grey-8"
        class="touch-btn"
        label="Zrušit"
        data-test="cancel"
        @click="resetToScan"
      />
    </template>
  </MobileFlowDialog>
</template>

<script setup lang="ts">
import {
  type BarcodeLookupResponse,
  type OutboundWarehouseOrderItemSchema,
  type WarehouseItemSchema,
  warehouseApiRoutesProductGetProductWarehouseInfo,
  warehouseApiRoutesWarehouseAssignOutboundWarehouseOrderItem,
} from '@/client'
import {
  getErrorCode,
  getPickErrorMessage,
  UNPACKING_DISABLED_CODE,
  unpackingDisabledMessage,
  useApi,
} from '@/composables/use-api'
import { useBarcodeLookup } from '@/composables/use-barcode-lookup'
import { usePrint } from '@/composables/use-print'
import { classifyPickScan, groupByLocation, isSerialized, sameCode } from '@/utils/scan-classifier'
import { computed, nextTick, ref, watch } from 'vue'
import UnrequestedCertificationWarning from '../certification/UnrequestedCertificationWarning.vue'
import CountryBadge from '../CountryBadge.vue'
import PackageTypeBadge from '../PackageTypeBadge.vue'
import BatchCertificationBadges from '../warehouse/BatchCertificationBadges.vue'
import MobileAmountInput from './MobileAmountInput.vue'
import MobileFlowDialog from './MobileFlowDialog.vue'
import ScanInput from './ScanInput.vue'

type Step = 'scan' | 'confirm-serialized' | 'scan-location' | 'amount'

/**
 * What the dialog needs of the requested row; a synthetic one (no `id`, no desired
 * package / batch) is enough when the pick is not tied to an existing V row.
 */
export type PickFlowItem = Pick<
  OutboundWarehouseOrderItemSchema,
  'product' | 'unit_of_measure' | 'amount'
> &
  Partial<
    Pick<
      OutboundWarehouseOrderItemSchema,
      | 'id'
      | 'desired_package_type_name'
      | 'desired_batch_code'
      | 'desired_batch_certification'
      | 'required_origin_country'
    >
  >

const props = defineProps<{
  warehouseOrderCode: string
  item: PickFlowItem
  /**
   * Replaces the assign call of the V row: takes the warehouse item and the amount to pick
   * and resolves to a (Czech) error message, or null when the pick succeeded.
   */
  assign?: (warehouseItemId: number, amount: number) => Promise<string | null>
}>()

const emit = defineEmits<{ (e: 'confirm'): void }>()

const show = defineModel<boolean>('show', { default: false })
const { onResponse } = useApi()
const { lookup, loading: lookupLoading } = useBarcodeLookup()
const { printBarcode } = usePrint()

const step = ref<Step>('scan')
const error = ref<string | null>(null)
const candidates = ref<WarehouseItemSchema[]>([])
const loadingSuggestions = ref(false)
const assigning = ref(false)
const serializedItem = ref<WarehouseItemSchema | null>(null)
const selectedLocation = ref<string | null>(null)
const pickAmount = ref<number | null>(null)
const certificationAck = ref(false)
const scanRef = ref<{ focus: () => void } | null>(null)

const requestedAmount = computed(() => Number(props.item.amount))
const certifiedRequested = computed(() => !!props.item.desired_batch_code)

const locations = computed(() =>
  groupByLocation(candidates.value).map((group) => ({
    ...group,
    certifiedCodes: [
      ...new Set(
        group.items.map((i) => i.batch?.certification?.code).filter((c): c is string => !!c),
      ),
    ],
  })),
)

const bulkLocations = computed(() =>
  groupByLocation(candidates.value.filter((i) => !isSerialized(i.tracking_level))),
)

const itemsAtSelectedLocation = computed(() =>
  candidates.value.filter(
    (i) => !isSerialized(i.tracking_level) && sameCode(i.location?.code, selectedLocation.value),
  ),
)
const maxAtLocation = computed(() =>
  itemsAtSelectedLocation.value.reduce((sum, i) => sum + i.amount, 0),
)

/** never pick more than requested, nor more than is available */
const maxPickAmount = computed(() => Math.min(requestedAmount.value, maxAtLocation.value))

/** the stock item the bulk pick takes from: one covering the amount, else the largest */
const bulkItem = computed(() => {
  const items = itemsAtSelectedLocation.value
  const amount = pickAmount.value ?? 0
  return (
    items.find((i) => i.amount >= amount) ??
    items.reduce<WarehouseItemSchema | undefined>(
      (best, i) => (!best || i.amount > best.amount ? i : best),
      undefined,
    )
  )
})

const isPartialSerialized = computed(
  () => !!serializedItem.value && serializedItem.value.amount > requestedAmount.value,
)

const isAmountValid = computed(() => {
  const amount = Number(pickAmount.value)
  return amount > 0 && amount <= (bulkItem.value?.amount ?? 0) && amount <= maxPickAmount.value
})

const labelItem = computed(() => serializedItem.value)

const stepTitle = computed(
  () =>
    ({
      scan: 'Vychystat položku',
      'confirm-serialized': isPartialSerialized.value ? 'Rozbalit balení' : 'Potvrdit výběr',
      'scan-location': 'Naskenujte lokaci',
      amount: 'Množství',
    })[step.value],
)

const pickedItem = computed(() =>
  step.value === 'confirm-serialized' ? serializedItem.value : bulkItem.value,
)
const unrequestedCertification = computed(() =>
  certifiedRequested.value ? null : (pickedItem.value?.batch?.certification?.code ?? null),
)
const certificationBlocked = computed(
  () => !!unrequestedCertification.value && !certificationAck.value,
)

const focusScan = () => nextTick(() => scanRef.value?.focus())

const resetToScan = () => {
  step.value = 'scan'
  error.value = null
  serializedItem.value = null
  selectedLocation.value = null
  pickAmount.value = null
  certificationAck.value = false
  focusScan()
}

const loadSuggestions = async () => {
  loadingSuggestions.value = true
  try {
    const response = await warehouseApiRoutesProductGetProductWarehouseInfo({
      path: { product_code: props.item.product.code },
      query: {
        package_type_name: props.item.desired_package_type_name ?? undefined,
        batch_code: props.item.desired_batch_code ?? undefined,
      },
    })
    const data = onResponse(response)
    candidates.value = (data?.data ?? []).flatMap((wh) => wh.locations.flatMap((l) => l.items))
  } finally {
    loadingSuggestions.value = false
  }
}

/** `wholeAmount`: amount of the picked item, used when `amount` is null (whole item) */
const assign = async (warehouseItemId: number, amount: number | null, wholeAmount: number) => {
  assigning.value = true
  try {
    if (props.assign) {
      const customError = await props.assign(warehouseItemId, amount ?? wholeAmount)
      if (customError) {
        resetToScan()
        error.value = customError
        return
      }
      emit('confirm')
      show.value = false
      return
    }
    if (props.item.id === undefined) return
    const response = await warehouseApiRoutesWarehouseAssignOutboundWarehouseOrderItem({
      path: { code: props.warehouseOrderCode, item_id: props.item.id },
      body: { warehouse_item_id: warehouseItemId, amount: amount !== null ? String(amount) : null },
    })
    const pickError = getPickErrorMessage(response)
    if (pickError) {
      onResponse(response, { hideNotification: true })
      resetToScan()
      error.value = pickError
      return
    }
    if (getErrorCode(response) === UNPACKING_DISABLED_CODE) {
      onResponse(response, { hideNotification: true })
      resetToScan()
      error.value = unpackingDisabledMessage(props.item.product.code)
      return
    }
    if (onResponse(response)) {
      emit('confirm')
      show.value = false
    }
  } finally {
    assigning.value = false
  }
}

const confirmSerialized = async () => {
  const picked = serializedItem.value
  if (!picked || certificationBlocked.value) return
  await assign(picked.id, isPartialSerialized.value ? requestedAmount.value : null, picked.amount)
}

const confirmBulk = async () => {
  const picked = bulkItem.value
  if (!picked || !isAmountValid.value || certificationBlocked.value) return
  await assign(picked.id, Number(pickAmount.value), Number(pickAmount.value))
}

const onItemScan = async (code: string) => {
  const result: BarcodeLookupResponse | null = await lookup(code, props.item.product.code)
  const scan = classifyPickScan(result, props.item.product.code)

  switch (scan.kind) {
    case 'unknown':
      error.value = `Kód „${code}“ nebyl nalezen. Naskenujte znovu.`
      break
    case 'wrong-product':
      error.value = `Špatný produkt! Hledáme ${props.item.product.name}. Naskenujte znovu.`
      break
    case 'location':
      error.value = 'Naskenována lokace – naskenujte kód zboží.'
      break
    case 'serialized': {
      serializedItem.value = scan.item
      certificationAck.value = false
      const needsPrompt =
        scan.item.amount > requestedAmount.value ||
        (!certifiedRequested.value && !!scan.item.batch?.certification?.code)
      if (needsPrompt) {
        step.value = 'confirm-serialized'
      } else {
        await assign(scan.item.id, null, scan.item.amount)
      }
      break
    }
    case 'bulk':
      step.value = 'scan-location'
      focusScan()
      break
  }
  if (error.value) focusScan()
}

const selectLocation = (code: string) => {
  const group = bulkLocations.value.find((l) => sameCode(l.code, code))
  if (!group) return
  selectedLocation.value = group.code
  pickAmount.value = Math.min(requestedAmount.value, group.totalAmount)
  certificationAck.value = false
  error.value = null
  step.value = 'amount'
}

const onLocationScan = async (code: string) => {
  if (bulkLocations.value.some((l) => sameCode(l.code, code))) {
    selectLocation(code)
    return
  }
  // the code may be a location barcode that differs from the location code
  const result = await lookup(code)
  const resolved = result?.found && result.entity_type === 'location' ? result.location?.code : null
  if (resolved && bulkLocations.value.some((l) => sameCode(l.code, resolved))) {
    selectLocation(resolved)
    return
  }
  error.value = resolved
    ? `Na lokaci ${resolved} není tento produkt k dispozici. Naskenujte jinou.`
    : `Lokace „${code}“ nenalezena nebo bez zásob. Naskenujte znovu.`
  focusScan()
}

const printLabel = async () => {
  const picked = labelItem.value
  const itemId = props.item.id
  if (!picked?.primary_barcode || itemId === undefined) return
  await printBarcode(picked.primary_barcode, picked.product.name, undefined, {
    gate: 'issue_note',
    recordCode: props.warehouseOrderCode,
    itemId,
  })
}

watch(show, (opened) => {
  if (opened) {
    resetToScan()
    void loadSuggestions()
    // scanRef only exists once the dialog content is rendered (after the slide-in)
    setTimeout(() => scanRef.value?.focus(), 350)
  }
})
</script>
