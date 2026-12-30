<template>
  <OrderItemCard
    v-if="cardLayout"
    :item="item"
    :currency="currency"
    :base-currency="baseCurrency"
    :readonly="readonly"
    :purchase-price="Number(pricing.avgPurchasePrice)"
    :selling-price="Number(item.document_unit_price)"
    :margin="item.is_returned ? undefined : margin"
    :own-code="item.customer_product_code"
    :own-code-missing="ownCodeMissing"
    :below-minimum-profit="belowMinimumProfit"
    :returned="item.is_returned"
    @edit="editDialog = true"
    @remove="removeDialog = true"
  >
    <template v-if="returnSelection?.active.value" #actions>
      <OutboundItemReturnControl :item="item" />
    </template>

    <template v-if="showAvailability" #availability>
      <ProductAvailability class="mt-1" :product-code="item.product.code" />
    </template>

    <template #requirements>
      <OutboundItemRequirementBadges
        class="mt-1"
        :package-type="item.desired_package_type_name"
        :batch-code="item.desired_batch_code"
        :batch-certification="item.desired_batch_certification"
        :origin-country="item.required_origin_country"
      />
    </template>
  </OrderItemCard>
  <div
    v-else
    :class="[
      'flex flex-col flex-1 gap-2',
      item.is_returned
        ? 'border-l-4 border-solid border-0 border-red pl-2 light:bg-red-50 dark:bg-red-9/20'
        : ownCodeMissing || belowMinimumProfit
          ? 'border-l-4 border-solid border-0 border-red pl-2'
          : '',
    ]"
  >
    <div class="flex items-center w-full flex-nowrap">
      <div class="w-12">
        <IndexRectangle :index="item.index + 1" />
      </div>
      <!-- Product -->
      <div class="w-xs">
        <router-link
          :to="{ name: 'productDetail', params: { productCode: item.product.code } }"
          class="link font-medium leading-tight"
          >{{ item.product.name }}</router-link
        >
        <div class="text-xs text-gray-5">
          <span class="font-semibold" v-if="item.customer_product_code" data-test="item-own-code">{{
            item.customer_product_code
          }}</span>
          <span class="mx-1" v-if="item.customer_product_code">|</span>{{ item.product.code }}
        </div>
        <ReturnedBadge v-if="item.is_returned" class="mt-1" />
        <MissingOwnCodeBadge v-if="ownCodeMissing" class="mt-1" />
        <NonPhysicalBadge v-if="item.product.non_physical" class="mt-1" />
        <BelowMinimumProfitBadge v-if="belowMinimumProfit" class="mt-1" />
        <ProductAvailability
          v-if="showAvailability"
          class="mt-1"
          :product-code="item.product.code"
        />
        <OutboundItemRequirementBadges
          class="mt-1"
          :package-type="item.desired_package_type_name"
          :batch-code="item.desired_batch_code"
          :batch-certification="item.desired_batch_certification"
          :origin-country="item.required_origin_country"
        />
      </div>

      <div class="grid items-center grid-cols-6 flex-1 text-right">
        <!-- Amount -->
        <div class="flex flex-col">
          <span class="text-lg font-bold tabular-nums" data-test="item-amount">{{
            shownAmount
          }}</span>
          <div class="text-xs text-gray-5">
            {{ shownAmount }} x <q-badge color="gray">{{ item.product.unit }}</q-badge>
          </div>
          <div v-if="item.returned_amount" class="text-xs text-muted" data-test="item-sold-amount">
            z {{ item.amount }}
          </div>
        </div>

        <!-- Purchase price -->
        <div v-if="canSeeCosts" class="flex flex-col" data-test="item-purchase-price">
          <span class="tabular-nums">{{ pricing.avgPurchasePrice.toFixed(2) }}</span>
          <span>{{ baseCurrency }}</span>
          <span class="text-xs text-muted">za {{ item.product.unit }}</span>
        </div>
        <div v-else />

        <!-- Unit price (asking price) -->
        <div>
          <div class="flex flex-col" data-test="item-unit-price">
            <div class="flex items-center justify-end">
              <PriceExplanationButton
                :currency="baseCurrency"
                :base-price="pricing.basePrice"
                :suggested-price="pricing.suggestedPrice"
                :avg-purchase-price="pricing.avgPurchasePrice"
                :selected-price="Number(item.unit_price)"
                :discount-percent="pricing.discountPercent"
                :reason="pricing.reason"
                :price-source="pricing.source"
              />
              <span class="tabular-nums font-semibold">{{ unitPrice }}</span>
            </div>
            <span>{{ currency }}</span>
          </div>
          <CustomerPriceBadge v-if="isCustomerPrice" />
          <div class="text-xs text-muted">za {{ item.product.unit }}</div>
          <div v-if="foreign" class="text-xs text-muted" data-test="item-unit-price-base">
            ≈ {{ Number(item.unit_price).toFixed(2) }} {{ baseCurrency }}
          </div>
        </div>

        <!-- Margin -->
        <div v-if="canSeeCosts" data-test="item-margin" class="flex flex-col">
          <template v-if="!item.is_returned && !incognitoMode">
            <span class="text-lg tabular-nums text-nowrap"
              ><MarginPercent :margin="margin" :danger="belowMinimumProfit" />
            </span>
            <span class="text-sm tabular-nums text-nowrap">
              <MarginText :margin="margin" :currency="baseCurrency" :danger="belowMinimumProfit" />
            </span>
          </template>
        </div>
        <div v-else />

        <!-- Total price -->
        <div class="flex flex-col">
          <span :class="['text-lg font-bold tabular-nums', item.is_returned ? 'text-red' : '']"
            >{{ item.is_returned ? '-' : '' }}{{ totalPrice }}</span
          >
          <span>{{ currency }}</span>
          <span v-if="foreign" class="text-xs text-muted" data-test="item-total-price-base">
            ≈ {{ shownBaseTotal.toFixed(2) }} {{ baseCurrency }}
          </span>
        </div>

        <!-- Actions -->
        <div class="flex gap-1 justify-end">
          <OutboundItemReturnControl v-if="returnSelection?.active.value" :item="item" />
          <template v-else-if="!item.is_returned">
            <EditIconButton @click="editDialog = true" :disable="readonly">
              <q-tooltip>Upravit</q-tooltip>
            </EditIconButton>
            <CloseIconButton @click="removeDialog = true" :disable="readonly">
              <q-tooltip>Odebrat</q-tooltip>
            </CloseIconButton>
          </template>
        </div>
      </div>
    </div>
    <CommentCard v-if="item.note" :title="item.note" />
  </div>

  <ConfirmDialog v-model:show="removeDialog" title="Odebrat položku" @confirm="$emit('remove')">
    Opravdu odebrat položku <strong>{{ item.product.name }}</strong
    >?
  </ConfirmDialog>

  <OutboundOrderItemUpsertDialog
    v-model:show="editDialog"
    :item="item"
    :currency="currency"
    :base-currency="baseCurrency"
    :exchange-rate="exchangeRate"
    :customer-code="customerCode"
    :requires-own-codes="requiresOwnCodes"
    :saving="saving"
    @save="saveItem"
  />
</template>

<script setup lang="ts">
import { useCostVisibility } from '@/composables/use-cost-visibility'
import { useAppSettings } from '@/composables/use-app-settings'
import type { OutboundOrderItemCreateSchema, OutboundOrderItemSchema } from '@/client'
import { useApi } from '@/composables/use-api'
import { useQuasar } from 'quasar'
import { useOrderItemCardLayout } from '@/composables/use-order-item-card-layout'
import { useMinimumProfit } from '@/composables/use-minimum-profit'
import {
  useOutboundDocumentApi,
  useOutboundDocumentKind,
} from '@/composables/use-outbound-document-api'
import { useReturnSelection } from '@/composables/use-return-selection'
import { calculateMargin } from '@/utils/margin'
import { itemIsBelowMinimumProfit } from '@/utils/minimum-profit'
import { computed, defineEmits, defineModel, defineProps, ref } from 'vue'
import CommentCard from '../CommentCard.vue'
import ProductAvailability from '../product/ProductAvailability.vue'
import OrderItemCard from './OrderItemCard.vue'
import CloseIconButton from '../common/buttons/CloseIconButton.vue'
import EditIconButton from '../common/buttons/EditIconButton.vue'
import ConfirmDialog from '../ConfirmDialog.vue'
import IndexRectangle from '../IndexRectangle.vue'
import OutboundItemRequirementBadges from './OutboundItemRequirementBadges.vue'
import BelowMinimumProfitBadge from './BelowMinimumProfitBadge.vue'
import MissingOwnCodeBadge from './MissingOwnCodeBadge.vue'
import NonPhysicalBadge from './NonPhysicalBadge.vue'
import OutboundItemReturnControl from './OutboundItemReturnControl.vue'
import ReturnedBadge from './ReturnedBadge.vue'
import MarginPercent from './MarginPercent.vue'
import MarginText from './MarginText.vue'
import OutboundOrderItemUpsertDialog from './OutboundOrderItemUpsertDialog.vue'
import CustomerPriceBadge from './CustomerPriceBadge.vue'
import PriceExplanationButton from './PriceExplanationButton.vue'

const { canSeeCosts } = useCostVisibility()
const { incognitoMode } = useAppSettings()
const props = defineProps<{
  /** Document currency (what the customer sees): selling prices and totals are in it. */
  currency: string
  /** Base currency: purchase prices and margins are in it. */
  baseCurrency: string
  /** Base currency units per 1 unit of the document currency (frozen on the order). */
  exchangeRate: number
  readonly?: boolean
  orderCode: string
  customerCode?: string
  /** Customer orders by own codes - every item has to have one. */
  requiresOwnCodes?: boolean
}>()

defineEmits<{ (e: 'remove'): void }>()

const item = defineModel<OutboundOrderItemSchema>('item', { required: true })

const ownCodeMissing = computed(() => !!props.requiresOwnCodes && !item.value.customer_product_code)

const { minimumMarkupPercent } = useMinimumProfit()
const belowMinimumProfit = computed(() =>
  itemIsBelowMinimumProfit(item.value, minimumMarkupPercent.value),
)

const returnSelection = useReturnSelection()

// stock status only makes sense on orders (not on calculations) and for physical goods
const showAvailability = computed(
  () => useOutboundDocumentKind() === 'order' && !item.value.product.non_physical,
)

const cardLayout = useOrderItemCardLayout()
const editDialog = ref(false)
const saving = ref(false)

const $q = useQuasar()
const { onResponse } = useApi()
const outboundDocumentApi = useOutboundDocumentApi()

// the edit dialog works on a draft - nothing is sent before it is saved
const saveItem = async (payload: OutboundOrderItemCreateSchema) => {
  saving.value = true
  try {
    const data = onResponse(
      await outboundDocumentApi.updateItem(props.orderCode, item.value.index, payload),
    )
    if (data?.data) {
      item.value = data.data
      editDialog.value = false
      $q.notify({ type: 'positive', message: 'Položka aktualizována' })
    }
  } finally {
    saving.value = false
  }
}
const removeDialog = ref(false)

const foreign = computed(() => props.currency !== props.baseCurrency)
const unitPrice = computed(() => Number(item.value.document_unit_price).toFixed(2))
// sold rows show what the customer keeps, returned rows their own (flagged) cost
const shownAmount = computed(() =>
  item.value.is_returned ? item.value.amount : item.value.kept_amount,
)
const shownBaseTotal = computed(() =>
  Number(item.value.is_returned ? item.value.total_price : item.value.kept_total_price),
)
const totalPrice = computed(() =>
  Number(
    item.value.is_returned ? item.value.document_total_price : item.value.kept_document_total_price,
  ).toFixed(2),
)

const pricing = computed(() => {
  const details = item.value.pricing_details
  const unit = Number(item.value.unit_price)
  return {
    basePrice: details?.base_price ?? item.value.product.base_price ?? unit,
    suggestedPrice: details?.suggested_unit_price ?? unit,
    avgPurchasePrice: details?.avg_purchase_price ?? item.value.product.purchase_price ?? 0,
    discountPercent: details?.discount_percent ?? 0,
    reason: details?.reason ?? 'Base selling price',
    source: details?.source ?? 'BASE_PRICE',
  }
})

const isCustomerPrice = computed(
  () =>
    pricing.value.source === 'CUSTOMER_OVERRIDE' &&
    Math.abs(Number(item.value.unit_price) - pricing.value.suggestedPrice) < 0.01,
)

const margin = computed(() =>
  calculateMargin(shownBaseTotal.value, Number(shownAmount.value) * pricing.value.avgPurchasePrice),
)
</script>
