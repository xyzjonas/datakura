<template>
  <div v-if="open" class="rounded border p-3 flex flex-col gap-3" data-test="quick-sell-panel">
    <div class="flex items-center gap-2">
      <QuickSellBadge />
      <span class="text-sm text-muted">Přidejte zboží naskenováním nebo vyhledáním.</span>
    </div>

    <MobileQuickSellProductSearch
      v-if="!scanned && !product"
      v-model:error="scanError"
      :loading="finding"
      @scan="find"
      @select="chooseProduct"
    />
    <template v-else>
      <div class="text-base font-semibold break-words" data-test="quick-sell-scanned">
        {{ scanned?.title ?? scanned?.code ?? product?.name }}
      </div>
      <div v-if="product" class="text-xs text-muted break-all">{{ product.code }}</div>
      <MobileAmountInput v-model="amount" :min="0" :step="1" :unit="product?.unit" />
      <div class="grid grid-cols-2 gap-2">
        <q-btn outline no-caps color="grey-7" label="Zrušit" class="touch-btn" @click="reset" />
        <q-btn
          unelevated
          no-caps
          color="primary"
          :label="product ? 'Vybrat z lokací' : 'Přidat a vychystat'"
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

    <MobilePickFlow
      v-if="product && amount"
      v-model:show="picking"
      :warehouse-order-code="order.code"
      :item="{ product, unit_of_measure: product.unit, amount: String(amount) }"
      :assign="pick"
      @confirm="reset"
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
  type ProductSchema,
} from '@/client'
import QuickSellBadge from '@/components/QuickSellBadge.vue'
import { useBarcodeLookup } from '@/composables/use-barcode-lookup'
import { useQuickSell } from '@/composables/use-quick-sell'
import { computed, ref } from 'vue'
import MobileAmountInput from './MobileAmountInput.vue'
import MobilePickFlow from './MobilePickFlow.vue'
import MobileQuickSellProductSearch from './MobileQuickSellProductSearch.vue'

/**
 * Quick sell (rychlý prodej) controls of a výdejka: scan / search the goods, choose the
 * amount and pick it like a regular pick (the row is added and picked in one go), or close
 * the sale. A scanned warehouse item is added as it is. Failures are shown inline (Czech).
 */
const order = defineModel<OutboundWarehouseOrderSchema>('order', { required: true })

const emit = defineEmits<{ (e: 'closed'): void }>()

const { loading, error, close, addAndPick } = useQuickSell()
const { lookup } = useBarcodeLookup()

/** a scanned warehouse item (added directly) ... */
const scanned = ref<CodeMatchSchema | null>(null)
/** ... or a product, whose stock is picked in the pick dialog */
const product = ref<ProductSchema | null>(null)
const picking = ref(false)
const amount = ref<number | null>(1)
const scanError = ref<string | null>(null)
const finding = ref(false)

const open = computed(
  () => order.value.is_quick && ['pending', 'started'].includes(order.value.state),
)

const reset = () => {
  scanned.value = null
  product.value = null
  picking.value = false
  amount.value = 1
  error.value = null
}

const chooseProduct = (chosen: ProductSchema) => {
  error.value = null
  product.value = chosen
}

/** the (single) product of the scanned batch's stock */
const productOfBatch = async (code: string): Promise<ProductSchema | null> => {
  const result = await lookup(code)
  const products = new Map(
    (result?.matching_items ?? []).map((item) => [item.product.code, item.product]),
  )
  return products.size === 1 ? ([...products.values()][0] ?? null) : null
}

const find = async (code: string) => {
  finding.value = true
  error.value = null
  try {
    const response = await warehouseApiRoutesWarehouseFindCode({ query: { code } })
    const matches = response.data?.data?.matches ?? []
    const item = matches.find((m) => m.entity_type === 'warehouse_item')
    if (item) {
      scanned.value = item
      return
    }
    const productMatch = matches.find((m) => m.entity_type === 'product')
    if (productMatch) {
      const lookedUp = await lookup(code)
      const found = lookedUp?.product
      if (!found || found.non_physical) {
        scanError.value = `„${productMatch.title ?? code}“ nelze vychystat`
        return
      }
      chooseProduct(found)
      return
    }
    if (matches.some((m) => m.entity_type === 'batch')) {
      const batchProduct = await productOfBatch(code)
      if (!batchProduct) {
        scanError.value = `Šarže „${code}“ nemá na skladě jednoznačné zboží`
        return
      }
      chooseProduct(batchProduct)
      return
    }
    scanError.value = `Kód „${code}“ není zboží ani skladová položka`
  } catch {
    scanError.value = 'Kód se nepodařilo vyhledat'
  } finally {
    finding.value = false
  }
}

/** warehouse item scanned: add it right away; product chosen: continue to the pick dialog */
const add = async () => {
  if (product.value) {
    picking.value = true
    return
  }
  const itemId = Number(scanned.value?.identifier)
  if (!itemId || !amount.value) return
  if ((await pick(itemId, amount.value)) === null) reset()
}

/** add and pick the warehouse item; the error message of a failure, null on success */
const pick = async (warehouseItemId: number, pickAmount: number): Promise<string | null> => {
  const updated = await addAndPick(order.value.code, warehouseItemId, pickAmount)
  if (!updated) return error.value ?? 'Operaci rychlého prodeje se nepodařilo dokončit.'
  order.value = updated
  return null
}

const closeSale = async () => {
  if (await close(order.value.order.code)) emit('closed')
}
</script>
