<template>
  <div class="flex flex-col gap-3 flex-1 min-w-0 max-w-full" data-test="mobile-inbound-detail">
    <!-- header -->
    <div class="flex flex-col gap-2 rounded border p-3 min-w-0">
      <div class="flex items-center justify-between gap-2 min-w-0">
        <div class="min-w-0">
          <div class="text-xs text-muted">PŘÍJEMKA</div>
          <div class="text-xl font-bold break-all leading-tight">{{ order.code }}</div>
        </div>
        <InboundWarehouseOrderStateBadge :state="order.state" class="flex-none" />
      </div>
      <div class="text-sm flex flex-col gap-1 min-w-0">
        <div class="flex justify-between gap-2">
          <span class="text-muted flex-none">{{ parentOrderPartnerLabel(order.order) }}</span>
          <span class="truncate text-right">{{
            parentOrderPartner(order.order)?.name ?? '-'
          }}</span>
        </div>
        <div class="flex justify-between gap-2">
          <span class="text-muted flex-none">Objednávka</span>
          <span class="truncate text-right">{{ order.order.code }}</span>
        </div>
        <div class="flex justify-between gap-2">
          <span class="text-muted flex-none">Vytvořeno</span>
          <span>{{ new Date(order.created).toLocaleDateString() }}</span>
        </div>
      </div>
      <div>
        <div class="text-sm font-semibold mb-1" data-test="order-progress">
          Zbývá {{ order.remaining_amount }} / {{ order.total_amount }}
        </div>
        <OrderProgress :order="order" height="18px" />
      </div>
    </div>

    <q-btn
      v-if="inTransit"
      unelevated
      no-caps
      color="positive"
      size="lg"
      icon="sym_o_delivery_truck_speed"
      label="Potvrdit příjezd"
      :loading="arriving"
      data-test="arrival-btn"
      @click="arrivalShown = true"
    />
    <ArrivalConfirmDialog
      v-if="inTransit"
      v-model:show="arrivalShown"
      v-model:location="arrivalLocation"
      @confirm="confirmArrival"
    />
    <div
      v-else-if="readonly"
      class="flex items-start gap-2 rounded bg-orange-1 text-orange-9 p-3"
      data-test="readonly-banner"
    >
      <q-icon name="sym_o_info" size="24px" class="flex-none" />
      <span class="text-base">
        Příjemka se zpracovává v kanceláři. Naskladňovat půjde po jejím potvrzení.
      </span>
    </div>

    <ScanInput
      v-if="!readonly"
      ref="scanRef"
      v-model:error="scanError"
      label="Skenovat položku"
      :loading="lookupLoading"
      @scan="onScan"
    />

    <!-- filter -->
    <div class="grid grid-cols-2 gap-2">
      <q-btn
        :outline="!showPending"
        :color="showPending ? 'primary' : 'grey-7'"
        no-caps
        size="lg"
        class="min-w-0"
        :label="`K naskladnění (${todoCount})`"
        data-test="filter-pending"
        @click="showPending = !showPending"
      />
      <q-btn
        :outline="!showDone"
        :color="showDone ? 'positive' : 'grey-7'"
        no-caps
        size="lg"
        class="min-w-0"
        :label="`Hotovo (${doneCount})`"
        data-test="filter-done"
        @click="showDone = !showDone"
      />
    </div>

    <!-- groups -->
    <div v-if="groups.length === 0" class="text-center text-muted py-6" data-test="empty-label">
      {{ emptyLabel }}
    </div>
    <q-expansion-item
      v-for="group in groups"
      :key="group.code"
      v-model="open[group.code]"
      class="border rounded overflow-hidden"
      header-class="px-3 py-2"
      data-test="product-group"
    >
      <template #header>
        <div class="flex flex-col min-w-0 w-full">
          <div class="text-base font-bold break-words leading-tight">{{ group.name }}</div>
          <div class="text-xs text-muted break-all">{{ group.code }}</div>
          <div class="text-sm mt-1 flex gap-3 flex-wrap">
            <span>{{ group.items.length }}× · {{ group.totalAmount }} {{ group.unit }}</span>
            <span class="text-orange">{{ group.pending }} k naskladnění</span>
            <span class="text-positive">{{ group.done }} hotovo</span>
          </div>
        </div>
      </template>
      <div class="flex flex-col gap-2 p-2">
        <q-btn
          v-if="group.labels.length > 0"
          unelevated
          no-caps
          color="primary"
          icon="sym_o_print"
          class="touch-btn"
          :label="`Vytisknout všechny štítky (${group.labels.length})`"
          :loading="printingGroup === group.code"
          data-test="group-print-all"
          @click="printGroup(group)"
        />
        <MobileInboundItemCard
          v-for="item in group.items"
          :key="item.id"
          :item="item"
          :warehouse-order-code="order.code"
          :gate="receiptGate"
          :warehouse-items="order.items"
          :allow-putaway="allowPutaway"
          @putaway="putawayItem = item"
        />
      </div>
    </q-expansion-item>

    <MobilePutawayFlow
      v-if="putawayItem"
      v-model:show="putawayShown"
      :warehouse-order-code="order.code"
      :gate="receiptGate"
      :item="putawayItem"
      @moved="onMoved"
    />
  </div>
</template>

<script setup lang="ts">
import {
  type InboundWarehouseOrderItemSchema,
  type InboundWarehouseOrderSchema,
  type LabelGate,
  warehouseApiRoutesWarehouseTransitionInboundWarehouseOrder,
} from '@/client'
import ArrivalConfirmDialog from '@/components/ArrivalConfirmDialog.vue'
import { useApi } from '@/composables/use-api'
import { useBarcodeLookup } from '@/composables/use-barcode-lookup'
import { usePrint } from '@/composables/use-print'
import { useQuasar } from 'quasar'
import { activeBucket, emptyItemsLabel } from '@/utils/empty-items-label'
import { parentOrderPartner, parentOrderPartnerLabel } from '@/utils/parent-order'
import { computed, reactive, ref, watch } from 'vue'
import OrderProgress from '../OrderProgress.vue'
import InboundWarehouseOrderStateBadge from '../putaway/InboundWarehouseOrderStateBadge.vue'
import MobileInboundItemCard from './MobileInboundItemCard.vue'
import MobilePutawayFlow from './MobilePutawayFlow.vue'
import ScanInput from './ScanInput.vue'

type Group = {
  code: string
  name: string
  unit: string
  items: InboundWarehouseOrderItemSchema[]
  totalAmount: number
  pending: number
  done: number
  /** the labels to print: the barcode of the item and the order item it belongs to */
  labels: { barcode: string; itemId: number }[]
}

const order = defineModel<InboundWarehouseOrderSchema>('order', { required: true })

const { lookup, loading: lookupLoading } = useBarcodeLookup()
const { printBarcodes } = usePrint()
const { onResponse } = useApi()
const $q = useQuasar()

const scanError = ref<string | null>(null)
const scanRef = ref<{ focus: () => void } | null>(null)
const showPending = ref(true)
const showDone = ref(true)
const open = reactive<Record<string, boolean>>({})
const printingGroup = ref<string | null>(null)
const putawayItem = ref<InboundWarehouseOrderItemSchema | null>(null)
const putawayShown = ref(false)

// the office confirms the receipt first - until then the order is read-only here
const inTransit = computed(() => order.value.state === 'in transit')
const arrivalShown = ref(false)
const arrivalLocation = ref<string>()
const arriving = ref(false)
const readonly = computed(() => ['draft', 'in transit'].includes(order.value.state))
const allowPutaway = computed(() => ['pending', 'started'].includes(order.value.state))

const todoCount = computed(() => order.value.order_items.filter((i) => i.pending).length)
const doneCount = computed(() => order.value.order_items.filter((i) => !i.pending).length)

const emptyLabel = computed(() =>
  emptyItemsLabel(
    'inbound',
    activeBucket(showPending.value, showDone.value),
    order.value.order_items.length > 0,
  ),
)

const groups = computed<Group[]>(() => {
  const map = new Map<string, Group>()
  for (const item of order.value.order_items) {
    if (item.pending ? !showPending.value : !showDone.value) continue
    const group = map.get(item.product.code) ?? {
      code: item.product.code,
      name: item.product.name,
      unit: item.unit_of_measure,
      items: [],
      totalAmount: 0,
      pending: 0,
      done: 0,
      labels: [],
    }
    group.items.push(item)
    group.totalAmount += Number(item.amount)
    if (item.pending) group.pending++
    else group.done++
    const barcode = order.value.items.find((w) => w.id === item.warehouse_item_id)?.primary_barcode
    if (barcode && !group.labels.some((l) => l.barcode === barcode))
      group.labels.push({ barcode, itemId: item.id })
    map.set(item.product.code, group)
  }
  return [...map.values()]
})

watch(putawayItem, (item) => {
  if (item) putawayShown.value = true
})

// leaving the flow returns the focus to the scan-to-find input
watch(putawayShown, (shown) => {
  if (!shown) {
    putawayItem.value = null
    setTimeout(() => scanRef.value?.focus(), 300)
  }
})

// receipts of production requests are labelled apart from the regular ones
const receiptGate = computed<LabelGate>(() =>
  order.value.order.type === 'Manufacturing' ? 'production_receipt' : 'goods_receipt',
)

const printGroup = async (group: Group) => {
  printingGroup.value = group.code
  try {
    await printBarcodes(
      group.labels.map(({ barcode, itemId }) => ({
        barcode,
        text: group.name,
        context: { gate: receiptGate.value, recordCode: order.value.code, itemId },
      })),
    )
  } finally {
    printingGroup.value = null
  }
}

const onScan = async (code: string) => {
  const result = await lookup(code)
  if (!result?.found) {
    scanError.value = `Kód „${code}“ nebyl nalezen`
    return
  }

  const items = order.value.order_items
  let match: InboundWarehouseOrderItemSchema | undefined
  let known = false
  if (result.entity_type === 'warehouse_item' && result.warehouse_item) {
    const id = result.warehouse_item.id
    const inOrder = items.filter((i) => i.warehouse_item_id === id)
    known = inOrder.length > 0
    match = inOrder.find((i) => i.pending)
  } else if (result.entity_type === 'product' && result.product) {
    const code = result.product.code
    const inOrder = items.filter((i) => i.product.code === code)
    known = inOrder.length > 0
    match = inOrder.find((i) => i.pending)
  } else {
    scanError.value = 'Naskenujte čárový kód položky nebo produktu'
    return
  }

  if (!known) {
    scanError.value = 'Položka není na této příjemce'
    return
  }
  if (!match) {
    scanError.value = 'Položka je už naskladněná'
    return
  }
  open[match.product.code] = true
  if (allowPutaway.value && match.warehouse_item_id) {
    putawayItem.value = match
  } else {
    scanError.value = 'Příjemku zatím nelze naskladňovat'
  }
}

const confirmArrival = async () => {
  if (!arrivalLocation.value) return
  arriving.value = true
  try {
    const data = onResponse(
      await warehouseApiRoutesWarehouseTransitionInboundWarehouseOrder({
        path: { code: order.value.code },
        body: { location_code: arrivalLocation.value },
      }),
    )
    if (!data) return
    order.value = data.data
    $q.notify({
      type: 'positive',
      message: 'Příjezd potvrzen',
      caption: `Příjemka ${order.value.code}`,
    })
  } finally {
    arriving.value = false
  }
}

const onMoved = (updated: InboundWarehouseOrderSchema) => {
  order.value = updated
}
</script>
