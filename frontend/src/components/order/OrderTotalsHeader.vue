<template>
  <div class="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-6" data-test="order-totals-header">
    <div v-if="showMargin && canSeeCosts" class="flex justify-between">
      <div class="flex flex-col gap-2 p-4">
        <span>Hodnota ve skladové ceně</span>
        <span>
          <strong class="text-lg">{{ formattedPurchaseValue }}</strong> {{ currency }}
        </span>
      </div>
      <q-separator vertical />
    </div>

    <div v-if="showMargin || canSeeCosts" class="flex justify-between">
      <div class="flex flex-col gap-2 p-4">
        <span>{{ showMargin ? 'Celková prodejní cena' : 'Celková nákupní cena' }}</span>
        <span class="text-primary">
          <strong class="text-lg" data-test="order-total-price">{{
            formattedDocumentTotalPrice
          }}</strong>
          {{ documentCurrency }}
        </span>
        <span v-if="isForeign" class="text-xs text-muted" data-test="order-total-base">
          = {{ formattedTotalPrice }} {{ currency }}
        </span>
      </div>
      <q-separator vertical />
    </div>

    <div v-if="showMarginFigures" class="flex justify-between" data-test="order-margin-percent">
      <div class="flex flex-col gap-2 p-4">
        <span>Marže</span>
        <span :class="marginColor">
          <strong class="text-lg">{{ formattedMarginPercent || '–' }}</strong>
        </span>
      </div>
      <q-separator vertical />
    </div>

    <div v-if="showMarginFigures" class="flex justify-between" data-test="order-markup-percent">
      <div class="flex flex-col gap-2 p-4">
        <span>Přirážka</span>
        <span :class="marginColor">
          <strong class="text-lg">{{ formattedMarkupPercent || '–' }}</strong>
        </span>
      </div>
      <q-separator vertical />
    </div>

    <div v-if="showMarginFigures" class="flex justify-between" data-test="order-profit">
      <div class="flex flex-col gap-2 p-4">
        <span>Zisk</span>
        <span :class="marginColor">
          <strong class="text-lg">{{ formattedMarginValue }}</strong> {{ currency }}
        </span>
      </div>
      <q-separator vertical />
    </div>

    <div class="flex justify-between">
      <div class="flex flex-col gap-2 p-4">
        <span>Hmotnost objednávky</span>
        <div class="flex gap-2 items-center">
          <q-icon name="sym_o_weight" size="sm" />
          <span>
            <strong class="text-lg">{{ formattedWeight }}</strong> kg
          </span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { useCostVisibility } from '@/composables/use-cost-visibility'
import { computed } from 'vue'
import { useAppSettings } from '@/composables/use-app-settings'
import { useOrderTotals, type OrderTotalsSource } from '@/composables/use-order-totals'

// Accepts any order-like object with items. Inbound orders have no selling side,
// so they pass `show-margin="false"` and only get price + weight.
const { canSeeCosts } = useCostVisibility()
const { incognitoMode } = useAppSettings()
const props = withDefaults(defineProps<{ order: OrderTotalsSource; showMargin?: boolean }>(), {
  showMargin: true,
})

const {
  formattedTotalPrice,
  formattedDocumentTotalPrice,
  formattedPurchaseValue,
  currency,
  documentCurrency,
  isForeign,
  formattedMarginValue,
  formattedMarginPercent,
  formattedMarkupPercent,
  formattedWeight,
  isMarginPositive,
  isBelowMinimum,
} = useOrderTotals(() => props.order)

const showMarginFigures = computed(() => props.showMargin && !incognitoMode.value)

const marginColor = computed(() =>
  isMarginPositive.value && !isBelowMinimum.value ? 'text-green' : 'text-red',
)
</script>
