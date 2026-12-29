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
        <ProductAvailability v-if="product" :product-code="product.code" class="w-fit mb-3" />
        <q-form ref="form" class="flex flex-col gap-2" @submit="submit">
          <div v-if="isEdit && product" class="mb-1" data-test="item-product">
            <router-link
              :to="{ name: 'productDetail', params: { productCode: product.code } }"
              class="link text-xl font-semibold leading-tight"
              >{{ product.name }}</router-link
            >
            <div class="text-xs text-gray-5 mt-0.5">{{ product.code }}</div>
          </div>
          <ProductSearchSelect v-else-if="!isEdit" ref="productSelect" v-model="product" />
          <q-input
            v-model.number="item.amount"
            outlined
            label="Počet"
            hint="Počet Kusů dle MJ"
            inputmode="numeric"
            :debounce="300"
            :rules="[rules.atLeastOne, rules.max9999]"
          >
            <template #append>
              <span class="text-sm">{{ productUom }}</span>
            </template>
          </q-input>
          <q-input
            :model-value="derivedUnitPrice"
            readonly
            outlined
            label="Nákupní cena"
            hint="Nákupní cena za MJ"
            inputmode="numeric"
            :error="priceSanityCheck"
            :error-message="`Nákupní cena se příliš liší od aktuální ceny produktu (${serverPurchasePrice} ${product?.currency}) o ${percentDifference}%!`"
          >
            <template #append>
              <span class="text-sm">{{ currency }} / {{ productUom }}</span>
            </template>
          </q-input>
          <q-input
            v-model.number="item.total_price"
            outlined
            label="Celková cena"
            hint="Celková cena položky"
            inputmode="numeric"
            :rules="[rules.atLeastZero, rules.max99999]"
          >
            <template #append>
              <span class="text-sm">{{ currency }}</span>
            </template>
          </q-input>
          <InboundItemPricingPanel
            v-model:product="product"
            :currency="currency"
            :new-purchase-price="Number(derivedUnitPrice) || 0"
            data-test="new-item-pricing"
          />
          <CountrySelect
            v-model="item.origin_country"
            label="Země původu"
            hint="Výchozí je země dodavatele"
          />
          <q-toggle
            v-model="item.requires_certification"
            label="Certifikované zboží"
            data-test="requires-certification"
          />
          <template v-if="item.requires_certification">
            <div
              v-if="existingCertification && !changeCertification"
              class="flex items-start gap-3 rounded border p-3 border-positive"
              data-test="existing-certification"
            >
              <q-icon name="sym_o_verified" color="positive" size="24px" />
              <div class="flex flex-col flex-1 min-w-0 gap-0.5">
                <span class="font-semibold">{{ existingCertification.code }}</span>
                <span v-if="existingCertification.description" class="text-xs text-gray-6">
                  {{ existingCertification.description }}
                </span>
                <CertificationFileLink :attachment="existingCertification.attachment" />
                <BatchBadge
                  v-if="source?.batch_code"
                  :batch-code="source.batch_code"
                  class="mt-1"
                />
              </div>
              <q-btn
                flat
                dense
                no-caps
                label="Změnit"
                data-test="change-certification"
                @click="changeCertification = true"
              />
            </div>
            <CertificationFields v-else v-model:draft="certificationDraft" optional />
          </template>
          <div class="flex gap-2 mt-3">
            <q-btn
              type="submit"
              unelevated
              color="primary"
              :label="isEdit ? 'uložit' : 'přidat'"
              class="h-[3rem] flex-1"
              data-test="submit"
              @click="keepOpen = false"
            />
            <q-btn
              v-if="!isEdit"
              type="submit"
              outline
              color="primary"
              label="přidat a nový"
              class="h-[3rem] flex-1"
              data-test="submit-and-new"
              @click="keepOpen = true"
            />
          </div>
        </q-form>
      </div>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import type { InboundOrderItemCreateSchema, InboundOrderItemSchema, ProductSchema } from '@/client'
import { rules } from '@/utils/rules'
import { computed, nextTick, ref, watch } from 'vue'
import type { QForm } from 'quasar'
import BatchBadge from '../warehouse/BatchBadge.vue'
import CertificationFields from '../certification/CertificationFields.vue'
import CertificationFileLink from '../certification/CertificationFileLink.vue'
import {
  emptyCertificationDraft,
  type CertificationDraft,
} from '../certification/certification-upload'
import CountrySelect from '../selects/CountrySelect.vue'
import ProductSearchSelect from '../selects/ProductSearchSelect.vue'
import InboundItemPricingPanel from './InboundItemPricingPanel.vue'
import ProductAvailability from '../product/ProductAvailability.vue'
import { round } from '@/utils/round'

const showDialog = defineModel('show', { default: false })

export interface InboundOrderItemUpsertDialogExpose {
  reset: (close?: boolean) => void
}

const props = defineProps<{
  currency: string
  /** country of the supplier - the default origin country of new items */
  supplierCountry?: string | null
  /** the row being edited - creates a new row when omitted */
  source?: InboundOrderItemSchema
}>()

const isEdit = computed(() => !!props.source)

// just for display purposes
const productUom = ref('')

const emptyItem = (): InboundOrderItemCreateSchema => ({
  product_code: '',
  product_name: '',
  amount: 0,
  total_price: 0,
  unit_price: 0,
  origin_country: props.supplierCountry ?? null,
  requires_certification: false,
})

const itemFromSource = (source: InboundOrderItemSchema): InboundOrderItemCreateSchema => ({
  product_code: source.product.code,
  product_name: source.product.name,
  amount: source.amount,
  total_price: round(source.total_price ?? 0),
  unit_price: round(source.unit_price ?? 0),
  origin_country: source.origin_country ?? null,
  requires_certification: source.requires_certification,
})

const item = ref<InboundOrderItemCreateSchema>(emptyItem())
const product = ref<ProductSchema>()
const serverPurchasePrice = ref(0)
/** Certificate supplied along with a certified row (attached once the row exists). */
const certificationDraft = ref<CertificationDraft>(emptyCertificationDraft())
/** An already attached certificate is kept unless the user chooses to replace it. */
const changeCertification = ref(false)
const existingCertification = computed(() => props.source?.certification ?? null)

const load = () => {
  certificationDraft.value = emptyCertificationDraft()
  changeCertification.value = false
  const source = props.source
  if (!source) {
    return
  }
  item.value = itemFromSource(source)
  product.value = source.product
  serverPurchasePrice.value = source.product.purchase_price ?? 0
  productUom.value = source.product.unit
}

load()

// every opening of the edit dialog starts from the current state of the row
watch(showDialog, (visible) => {
  if (visible && isEdit.value) {
    load()
  }
})

watch(
  () => props.supplierCountry,
  (country) => {
    if (!isEdit.value) {
      item.value.origin_country = country ?? null
    }
  },
)

const allowedPercent = 20
const derivedUnitPrice = computed(() => {
  if (!item.value.amount) {
    return serverPurchasePrice.value
  }
  if (!item.value.total_price) {
    return serverPurchasePrice.value
  }
  return round(item.value.total_price / item.value.amount)
})

const percentDifference = computed(() => {
  if (!serverPurchasePrice.value) {
    return 0
  }
  return round((1 - derivedUnitPrice.value / serverPurchasePrice.value) * 100)
})
const priceSanityCheck = computed(() => {
  if (!product.value) {
    return false
  }
  return percentDifference.value > allowedPercent || percentDifference.value < -allowedPercent
})

// keyed on the code: saving a new base price swaps the product object but must not reset the prices
watch(
  () => product.value?.code,
  () => {
    const newValue = product.value
    if (isEdit.value) {
      return
    }
    if (newValue) {
      item.value.product_code = newValue.code
      item.value.product_name = newValue.name
      item.value.unit_price = newValue.purchase_price ?? 0
      item.value.total_price = (newValue.purchase_price ?? 0) * item.value.amount
      serverPurchasePrice.value = newValue.purchase_price ?? 0
      productUom.value = newValue.unit
    } else {
      item.value.product_code = ''
      item.value.product_name = ''
    }
  },
)

watch(
  () => item.value.amount,
  (newAmount) => {
    if (item.value.total_price <= 0) {
      item.value.total_price = round((item.value.unit_price ?? 0) * newAmount)
    }
  },
)

const emit = defineEmits<{
  (
    e: 'save',
    item: InboundOrderItemCreateSchema,
    keepOpen: boolean,
    certification: CertificationDraft | null,
  ): void
}>()

const form = ref<QForm>()
const productSelect = ref<InstanceType<typeof ProductSearchSelect>>()
const keepOpen = ref(false)

const submit = () => {
  const replacesCertification = !existingCertification.value || changeCertification.value
  emit(
    'save',
    { ...item.value, unit_price: derivedUnitPrice.value },
    keepOpen.value,
    item.value.requires_certification && replacesCertification ? certificationDraft.value : null,
  )
  keepOpen.value = false
}

const reset = (close = true) => {
  if (isEdit.value) {
    load()
  } else {
    item.value = emptyItem()
    certificationDraft.value = emptyCertificationDraft()
    product.value = undefined
  }
  if (close) {
    showDialog.value = false
    return
  }
  nextTick(() => {
    form.value?.resetValidation()
    productSelect.value?.focus()
  })
}

defineExpose<InboundOrderItemUpsertDialogExpose>({
  reset,
})
</script>
