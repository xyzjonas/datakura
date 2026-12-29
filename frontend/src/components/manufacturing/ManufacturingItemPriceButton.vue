<template>
  <div v-if="editable || item.added_price != null" class="flex items-center gap-2 mt-1">
    <q-btn
      v-if="editable"
      flat
      dense
      no-caps
      size="sm"
      icon="sym_o_payments"
      :color="item.added_price == null ? 'warning' : undefined"
      :label="
        item.added_price == null
          ? 'Zadat přirážku výroby'
          : `Přirážka výroby: ${formatCurrency(item.added_price)}`
      "
      data-test="price-open"
    />
    <span v-else class="text-xs text-muted tabular-nums" data-test="price-readonly">
      Přirážka výroby: {{ formatCurrency(item.added_price) }}
    </span>
  </div>
</template>

<script setup lang="ts">
import type { ManufacturingOrderItemSchema } from '@/client'
import { formatCurrency } from '@/utils/format-number'

defineProps<{ item: ManufacturingOrderItemSchema; editable?: boolean }>()
</script>
