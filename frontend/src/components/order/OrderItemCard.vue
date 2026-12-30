<template>
  <div
    :class="[
      'w-full flex flex-col gap-2.5 p-3.5 rounded-xl border border-solid light:bg-white shadow-sm',
      returned
        ? 'border-red-4 border-2 light:bg-red-50 dark:bg-red-9/20'
        : ownCodeMissing || belowMinimumProfit
          ? 'border-red border-2'
          : 'light:border-slate-200 dark:border-gray-7',
    ]"
    data-test="order-item-card"
  >
    <div class="flex items-start justify-between gap-2">
      <div class="flex items-start gap-2 flex-1 min-w-0">
        <span
          class="inline-flex items-center justify-center px-1.5 py-0.5 text-xs font-semibold rounded border border-solid shrink-0 light:text-slate-600 light:bg-slate-100 light:border-slate-200 dark:border-gray-7"
          data-test="item-index"
          >#{{ item.index + 1 }}</span
        >
        <div class="flex flex-col min-w-0">
          <router-link
            :to="{ name: 'productDetail', params: { productCode: item.product.code } }"
            class="link text-sm font-semibold leading-snug break-words"
            >{{ item.product.name }}</router-link
          >
          <!-- CODE  -->
          <div class="text-xs text-gray-5">
            <span class="font-semibold" v-if="ownCode" data-test="item-own-code">{{
              ownCode
            }}</span>
            <span class="mx-1" v-if="ownCode">|</span>{{ item.product.code }}
          </div>
          <ReturnedBadge v-if="returned" class="mt-1 self-start" />
          <MissingOwnCodeBadge v-if="ownCodeMissing" class="mt-1 self-start" />
          <NonPhysicalBadge v-if="item.product.non_physical" class="mt-1 self-start" />
          <BelowMinimumProfitBadge v-if="belowMinimumProfit" class="mt-1 self-start" />
          <CertificationBadge
            class="mt-1 self-start"
            :requires-certification="requiresCertification"
            :certification="certification"
          />
          <slot name="requirements" />
          <slot name="availability" />
        </div>
      </div>
      <div class="flex items-center gap-1 shrink-0">
        <slot name="actions">
          <template v-if="!returned">
            <EditIconButton class="min-w-9 min-h-9" :disable="readonly" @click="$emit('edit')" />
            <CloseIconButton class="min-w-9 min-h-9" :disable="readonly" @click="$emit('remove')" />
          </template>
        </slot>
      </div>
    </div>

    <div
      class="flex items-center justify-between px-2.5 py-1.5 rounded-lg light:bg-slate-50 dark:bg-dark-6"
      data-test="item-amount"
    >
      <div class="flex items-center gap-2 text-xs">
        <q-icon name="sym_o_inventory_2" size="1rem" color="primary" />
        <span class="font-semibold tabular-nums">{{ shownAmount }} {{ item.product.unit }}</span>
      </div>
    </div>

    <div class="pt-1 flex flex-col gap-1.5 border-0 border-t border-solid light:border-slate-100">
      <div class="flex items-center justify-between text-xs text-slate-500">
        <div v-if="canSeeCosts" data-test="item-purchase-price">
          Nákupní / {{ item.product.unit }}:
          <span class="font-medium">{{ money(purchasePrice, baseCurrency ?? currency) }}</span>
        </div>
        <div v-if="sellingPrice !== undefined" class="text-right" data-test="item-unit-price">
          Prodejní / {{ item.product.unit }}:
          <span class="font-medium">{{ money(sellingPrice) }}</span>
        </div>
      </div>

      <div class="flex items-end justify-between mt-0.5">
        <div
          v-if="canSeeCosts && margin && !incognitoMode"
          class="flex flex-col"
          data-test="item-margin"
        >
          <span class="text-[11px] text-slate-500">Marže položky</span>
          <span
            :class="[
              'text-xs font-semibold',
              margin.amount >= 0 && !belowMinimumProfit ? 'text-green-600' : 'text-red',
            ]"
          >
            {{ formatDecimal(margin.amount, true) }} {{ baseCurrency ?? currency }}
            <span class="text-[11px] font-medium"
              >({{ formatDecimal(margin.percent, true) }} %)</span
            >
          </span>
        </div>
        <div v-else />
        <span
          :class="['text-base font-bold tabular-nums leading-none', returned ? 'text-red' : '']"
          data-test="item-total-price"
          >{{ returned ? '-' : '' }}{{ money(shownTotal) }}</span
        >
      </div>
    </div>

    <div v-if="item.note" class="text-xs text-muted">{{ item.note }}</div>
  </div>
</template>

<script setup lang="ts">
import { useCostVisibility } from '@/composables/use-cost-visibility'
import { useAppSettings } from '@/composables/use-app-settings'
import { computed } from 'vue'
import { formatDecimal } from '@/utils/format-number'
import type { Margin } from '@/utils/margin'
import CertificationBadge from '../certification/CertificationBadge.vue'
import CloseIconButton from '../common/buttons/CloseIconButton.vue'
import EditIconButton from '../common/buttons/EditIconButton.vue'
import BelowMinimumProfitBadge from './BelowMinimumProfitBadge.vue'
import MissingOwnCodeBadge from './MissingOwnCodeBadge.vue'
import NonPhysicalBadge from './NonPhysicalBadge.vue'
import ReturnedBadge from './ReturnedBadge.vue'

const { canSeeCosts } = useCostVisibility()
const { incognitoMode } = useAppSettings()
const props = defineProps<{
  item: {
    index: number
    amount: number
    total_price?: number | null
    document_total_price?: number
    /** Sales rows with goods taken back: what the customer keeps (not for returned rows). */
    kept_amount?: number
    kept_document_total_price?: number
    note?: string | null
    product: { code: string; name: string; unit: string; non_physical?: boolean }
  }
  /** Document currency: selling price and total are shown in it. */
  currency: string
  /** Currency of the purchase price and the margin (defaults to `currency`). */
  baseCurrency?: string
  readonly?: boolean
  /** Inbound only. */
  requiresCertification?: boolean
  /** Inbound only. */
  certification?: { code: string } | null
  purchasePrice?: number
  /** Outbound only. */
  sellingPrice?: number
  /** Outbound only. */
  margin?: Margin
  /** Outbound only: the customer's own code of the product (shown instead of ours). */
  ownCode?: string | null
  /** Outbound only: the customer requires own codes, but this item has none. */
  ownCodeMissing?: boolean
  /** Outbound only: the profit of this item is below the configured minimum. */
  belowMinimumProfit?: boolean
  /** Outbound only: goods taken back from the customer - not sold, subtracted from the totals. */
  returned?: boolean
}>()

defineEmits<{ (e: 'edit'): void; (e: 'remove'): void }>()

const money = (value: number | undefined, currency = props.currency) =>
  `${formatDecimal(Number(value))} ${currency}`

// a sold row shows what the customer keeps, a returned row its own cost
const shownAmount = computed(() =>
  props.returned ? props.item.amount : (props.item.kept_amount ?? props.item.amount),
)
const shownTotal = computed(() =>
  props.returned
    ? (props.item.document_total_price ?? props.item.total_price ?? 0)
    : (props.item.kept_document_total_price ??
      props.item.document_total_price ??
      props.item.total_price ??
      0),
)
</script>
