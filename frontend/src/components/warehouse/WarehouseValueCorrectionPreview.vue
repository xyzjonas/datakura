<template>
  <div class="flex flex-col gap-2" data-test="preview">
    <div class="grid grid-cols-2 gap-x-4 gap-y-1 text-sm">
      <span class="text-muted">Aktuální hodnota</span>
      <strong data-test="current">{{
        formatCurrency(preview.current_value, preview.currency)
      }}</strong>
      <span class="text-muted">Cílová hodnota</span>
      <strong data-test="target">{{
        formatCurrency(preview.target_value, preview.currency)
      }}</strong>
      <span class="text-muted">Koeficient</span>
      <strong data-test="factor">{{ Number(preview.factor) }}</strong>
      <span class="text-muted">Očekávaná odchylka (zaokrouhlení)</span>
      <strong data-test="residual">
        {{ formatCurrency(preview.expected_residual, preview.currency) }}
      </strong>
      <span class="text-muted">Dotčené produkty</span>
      <strong data-test="affected">
        {{ preview.affected_count }}
        <span v-if="preview.skipped_count" class="text-negative">
          (z toho {{ preview.skipped_count }} bez změny)
        </span>
      </strong>
    </div>

    <q-markup-table flat dense class="max-h-72 overflow-auto">
      <thead>
        <tr>
          <th class="text-left">Produkt</th>
          <th class="text-right">Skladem</th>
          <th class="text-right">Stará cena</th>
          <th class="text-right">Nová cena</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="product in preview.products" :key="product.product_id" data-test="product-row">
          <td>
            <router-link
              :to="{ name: 'productDetail', params: { productCode: product.code } }"
              class="text-primary underline"
              target="_blank"
            >
              {{ product.name }}
            </router-link>
            <q-tooltip v-if="product.skipped_reason">{{ product.skipped_reason }}</q-tooltip>
          </td>
          <td class="text-right">{{ Number(product.amount) }}</td>
          <td class="text-right">{{ formatCurrency(product.old_price, product.currency) }}</td>
          <td class="text-right" :class="product.skipped_reason ? 'text-negative' : 'font-bold'">
            {{ formatCurrency(product.new_price, product.currency) }}
          </td>
        </tr>
      </tbody>
    </q-markup-table>
    <div
      v-if="preview.affected_count > preview.products.length"
      class="text-xs text-muted"
      data-test="truncated"
    >
      Zobrazeno {{ preview.products.length }} nejhodnotnějších produktů z
      {{ preview.affected_count }}.
    </div>
  </div>
</template>

<script setup lang="ts">
import type { WarehouseValueCorrectionPreviewSchema } from '@/client'
import { formatCurrency } from '@/utils/format-number'

defineProps<{ preview: WarehouseValueCorrectionPreviewSchema }>()
</script>
