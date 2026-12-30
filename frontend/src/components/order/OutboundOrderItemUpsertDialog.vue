<template>
  <q-dialog v-model="showDialog" position="bottom">
    <q-card class="w-full">
      <div class="p-4 flex flex-col">
        <div class="w-full flex justify-between items-center mb-3">
          <span class="text-2xl uppercase">{{
            isEdit ? 'Upravit položku' : 'Přidat položku'
          }}</span>
          <q-btn flat round icon="close" v-close-popup />
        </div>
        <ProductAvailability
          v-if="currentProduct"
          :product-code="currentProduct.code"
          class="w-fit mb-3"
        />
        <q-form ref="form" class="flex flex-col gap-2" @submit="save">
          <div v-if="item" class="flex flex-col" data-test="locked-product">
            <router-link
              :to="{ name: 'productDetail', params: { productCode: item.product.code } }"
              class="link text-lg font-semibold leading-tight"
              >{{ item.product.name }}</router-link
            >
            <span class="text-xs text-gray-5">{{ item.product.code }}</span>
          </div>
          <ProductSearchSelect v-else ref="productSelect" v-model="product" />
          <q-input
            v-model.number="draft.amount"
            outlined
            label="Počet"
            hint="Počet Kusů dle MJ"
            inputmode="numeric"
            :rules="[rules.atLeastOne, rules.max9999]"
            @update:model-value="recalcTotalFromUnit"
          >
            <template #append>
              <span class="text-sm">{{ productUom }}</span>
            </template>
          </q-input>
          <SellingPriceEditor
            v-model="draft.unit_price"
            :currency="currency"
            :base-currency="baseCurrency"
            :exchange-rate="exchangeRate"
            :unit="productUom"
            :base-price="pricingContext.basePrice"
            :suggested-price="pricingContext.suggestedPrice"
            :avg-purchase-price="pricingContext.avgPurchasePrice"
            :discount-percent="pricingContext.discountPercent"
            :reason="pricingContext.reason"
            :price-source="pricingContext.source"
            :can-persist-override="!!customerCode && !!currentProduct"
            :override-saving="isPersistingOverride"
            @update:model-value="recalcTotalFromUnit"
            @persist-override="persistOverrideForCustomer"
          />
          <q-input
            v-model.number="draft.total_price"
            outlined
            label="Celková cena"
            :hint="totalHint"
            inputmode="numeric"
            :rules="[rules.atLeastOne, rules.max99999]"
            @update:model-value="recalcUnitFromTotal"
          >
            <template #append>
              <span class="text-sm">{{ currency }}</span>
            </template>
          </q-input>
          <ItemMarginSummary
            v-if="currentProduct"
            :currency="baseCurrency"
            :amount="draft.amount"
            :purchase-price="baseAvgPurchasePrice"
            :total-price="toBase(draft.total_price ?? 0, exchangeRate)"
          />
          <CustomerProductCodeInput
            v-if="requiresOwnCodes"
            v-model="draft.customer_product_code"
            required
          />
          <OutboundItemRequirements
            v-model:package-type-name="draft.desired_package_type_name"
            v-model:batch-code="draft.desired_batch_code"
            v-model:batch-certification="batchCertification"
            v-model:origin-country="draft.required_origin_country"
            :product-name="draft.product_name"
            :product-code="draft.product_code"
          />
          <div class="flex flex-col gap-2">
            <q-btn
              flat
              dense
              no-caps
              :icon="showNote ? 'expand_less' : 'expand_more'"
              :label="showNote ? 'Skrýt poznámku' : 'Přidat poznámku'"
              class="self-start text-muted"
              data-test="toggle-note"
              @click="toggleNote"
            />
            <q-input
              v-if="showNote"
              v-model.trim="draft.note"
              outlined
              label="Poznámka"
              type="textarea"
              autogrow
            />
          </div>
          <div class="flex gap-2 mt-3">
            <q-btn
              type="submit"
              unelevated
              color="primary"
              label="Uložit"
              class="h-[3rem] flex-1"
              data-test="save"
              :loading="saving"
              @click="keepOpen = false"
            />
            <q-btn
              v-if="!isEdit"
              type="submit"
              outline
              color="primary"
              label="přidat a nový"
              class="h-[3rem] flex-1"
              data-test="save-and-new"
              @click="keepOpen = true"
            />
            <q-btn
              flat
              color="primary"
              label="Zrušit"
              class="h-[3rem] flex-1"
              data-test="cancel"
              v-close-popup
            />
          </div>
        </q-form>
      </div>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesProductGetProductCustomerCodes,
  warehouseApiRoutesProductGetProductSellingPrice,
  warehouseApiRoutesProductUpsertProductCustomerPriceOverride,
  type OutboundOrderItemCreateSchema,
  type OutboundOrderItemSchema,
  type ProductSchema,
} from '@/client'
import { useApi } from '@/composables/use-api'
import { fromBase, toBase } from '@/utils/currency'
import { round } from '@/utils/round'
import { rules } from '@/utils/rules'
import { computed, nextTick, ref, watch } from 'vue'
import { useQuasar, type QForm } from 'quasar'
import ProductSearchSelect from '../selects/ProductSearchSelect.vue'
import ProductAvailability from '../product/ProductAvailability.vue'
import CustomerProductCodeInput from './CustomerProductCodeInput.vue'
import ItemMarginSummary from './ItemMarginSummary.vue'
import OutboundItemRequirements from './OutboundItemRequirements.vue'
import SellingPriceEditor from './SellingPriceEditor.vue'

/** Pricing of the product (base currency) the price editor derives its hints from. */
type PricingInfo = {
  base_price?: number
  final_price?: number
  avg_purchase_price?: number
  discount_percent?: number
  reason?: string
  source?: string
}

export interface OutboundOrderItemUpsertDialogExpose {
  reset: (close?: boolean) => void
}

const $q = useQuasar()
const { onResponse } = useApi()

const props = defineProps<{
  /** Document currency: the prices are entered in it. */
  currency: string
  baseCurrency: string
  /** Base currency units per 1 unit of the document currency. */
  exchangeRate: number
  customerCode?: string
  /** Customer orders by own codes - the code field is shown (and highlighted when empty). */
  requiresOwnCodes?: boolean
  /** Saving is in progress (the parent calls the API). */
  saving?: boolean
}>()

const emit = defineEmits<{
  (e: 'save', item: OutboundOrderItemCreateSchema, keepOpen: boolean): void
}>()

const showDialog = defineModel<boolean>('show', { default: false })
/** The edited item - add mode when missing. The dialog never mutates it, it edits a draft. */
const item = defineModel<OutboundOrderItemSchema | undefined>('item', { default: undefined })

const isEdit = computed(() => !!item.value)

const blankDraft = (): OutboundOrderItemCreateSchema => ({
  product_code: '',
  product_name: '',
  amount: 0,
  total_price: 0,
  unit_price: 0,
  desired_package_type_name: null,
  desired_batch_code: null,
  required_origin_country: null,
  note: null,
  customer_product_code: null,
})

const draft = ref<OutboundOrderItemCreateSchema>(blankDraft())
const product = ref<ProductSchema>()
const pricing = ref<PricingInfo>()
const showNote = ref(false)
const isPersistingOverride = ref(false)
const keepOpen = ref(false)
const form = ref<QForm>()
const productSelect = ref<InstanceType<typeof ProductSearchSelect>>()

/** Certification of the chosen batch - display only (the server derives it from the batch). */
const batchCertification = ref<{ id?: number; code: string } | null>(null)

const currentProduct = computed<ProductSchema | undefined>(() =>
  item.value ? item.value.product : product.value,
)
const productUom = computed(() => currentProduct.value?.unit ?? '')

const foreign = computed(() => props.currency !== props.baseCurrency)

/** Prices of the system are in the base currency, the form is in the document one. */
const toDocument = (basePrice: number) =>
  foreign.value ? round(fromBase(basePrice, props.exchangeRate)) : basePrice

const totalHint = computed(() =>
  foreign.value
    ? `Celková cena položky ≈ ${toBase(draft.value.total_price ?? 0, props.exchangeRate).toFixed(2)} ${props.baseCurrency}`
    : 'Celková cena položky',
)

const baseAvgPurchasePrice = computed(
  () => pricing.value?.avg_purchase_price ?? currentProduct.value?.purchase_price ?? 0,
)

const pricingContext = computed(() => ({
  basePrice: toDocument(pricing.value?.base_price ?? currentProduct.value?.base_price ?? 0),
  suggestedPrice: toDocument(pricing.value?.final_price ?? currentProduct.value?.base_price ?? 0),
  avgPurchasePrice: toDocument(baseAvgPurchasePrice.value),
  discountPercent: pricing.value?.discount_percent ?? 0,
  reason: pricing.value?.reason ?? 'Base selling price',
  source: pricing.value?.source ?? 'BASE_PRICE',
}))

const recalcTotalFromUnit = () => {
  draft.value.total_price = round((draft.value.unit_price ?? 0) * draft.value.amount)
}

const recalcUnitFromTotal = () => {
  if (!draft.value.amount) {
    draft.value.unit_price = 0
    return
  }
  draft.value.unit_price = (draft.value.total_price ?? 0) / draft.value.amount
}

/** Fresh draft: a copy of the edited item (amounts as entered) or an empty one. */
const initDraft = () => {
  const current = item.value
  if (!current) {
    draft.value = blankDraft()
    batchCertification.value = null
    pricing.value = undefined
    product.value = undefined
    showNote.value = false
    return
  }
  const details = current.pricing_details
  draft.value = {
    product_code: current.product.code,
    product_name: current.product.name,
    amount: current.amount,
    total_price: round(current.document_total_price),
    unit_price: round(current.document_unit_price),
    desired_package_type_name: current.desired_package_type_name ?? null,
    desired_batch_code: current.desired_batch_code ?? null,
    required_origin_country: current.required_origin_country ?? null,
    note: current.note ?? null,
    customer_product_code: current.customer_product_code ?? null,
    index: current.index,
  }
  batchCertification.value = current.desired_batch_certification ?? null
  pricing.value = {
    base_price: details?.base_price,
    final_price: details?.suggested_unit_price,
    avg_purchase_price: details?.avg_purchase_price ?? undefined,
    discount_percent: details?.discount_percent ?? undefined,
    reason: details?.reason ?? undefined,
    source: details?.source ?? undefined,
  }
  showNote.value = !!current.note
}

// a fresh draft every time the dialog opens (no stale state of a cancelled edit)
watch(
  showDialog,
  (visible) => {
    if (visible) {
      initDraft()
      nextTick(() => form.value?.resetValidation())
    }
  },
  { immediate: true },
)

// add mode: the product is picked in the dialog
watch(product, (newValue: ProductSchema | undefined) => {
  if (item.value) return

  const resolvePricing = async () => {
    if (!newValue) {
      draft.value.product_code = ''
      draft.value.product_name = ''
      pricing.value = undefined
      return
    }

    draft.value.product_code = newValue.code
    draft.value.product_name = newValue.name

    const response = await warehouseApiRoutesProductGetProductSellingPrice({
      path: { product_code: newValue.code },
      query: { customer_code: props.customerCode },
    })
    const data = onResponse(response)
    if (data?.data) {
      pricing.value = data.data
      draft.value.unit_price = toDocument(data.data.final_price)
    } else {
      pricing.value = undefined
      draft.value.unit_price = toDocument(newValue.base_price ?? 0)
    }
    recalcTotalFromUnit()
  }

  // prefill the code the customer already uses for this product
  const resolveOwnCode = async () => {
    draft.value.customer_product_code = null
    if (!newValue || !props.requiresOwnCodes) {
      return
    }
    const response = await warehouseApiRoutesProductGetProductCustomerCodes({
      path: { product_code: newValue.code },
    })
    const entries = onResponse(response)?.data ?? []
    const own = entries.find((entry) => entry.customer.code === props.customerCode)
    if (own && product.value?.code === newValue.code) {
      draft.value.customer_product_code = own.code
    }
  }

  void resolvePricing()
  void resolveOwnCode()
})

const toggleNote = () => {
  showNote.value = !showNote.value
  if (!showNote.value) {
    draft.value.note = null
  }
}

const persistOverrideForCustomer = async () => {
  const code = currentProduct.value?.code
  if (!props.customerCode || !code) return
  isPersistingOverride.value = true
  const baseUnitPrice = Number(toBase(draft.value.unit_price ?? 0, props.exchangeRate).toFixed(4))
  const response = await warehouseApiRoutesProductUpsertProductCustomerPriceOverride({
    path: { product_code: code },
    // customer prices are always in the base currency
    body: { customer_code: props.customerCode, fixed_price: baseUnitPrice },
  })
  isPersistingOverride.value = false
  const data = onResponse(response)
  if (!data?.data) return
  // saved right away (separate endpoint), the item itself only on "Uložit"
  pricing.value = { ...pricing.value, ...data.data }
  $q.notify({ type: 'positive', message: 'Cena uložena jako zákaznický override' })
}

const save = () => {
  // a price entered in a foreign currency is stored as it is, the base one is derived from it
  const payload: OutboundOrderItemCreateSchema = foreign.value
    ? { ...draft.value, total_price: null, document_total_price: draft.value.total_price }
    : { ...draft.value }
  emit('save', payload, keepOpen.value)
  keepOpen.value = false
}

const reset = (close = true) => {
  initDraft()
  if (close) {
    showDialog.value = false
    return
  }
  nextTick(() => {
    form.value?.resetValidation()
    productSelect.value?.focus()
  })
}

defineExpose<OutboundOrderItemUpsertDialogExpose>({
  reset,
})
</script>
