<template>
  <div class="flex flex-col gap-3 w-full">
    <div class="flex items-center justify-between">
      <h1 class="text-3xl font-bold">Korekce zásob</h1>
      <q-btn
        v-if="canConfirm"
        flat
        color="primary"
        icon="sym_o_summarize"
        label="Uzávěrky"
        data-test="open-snapshots"
        @click="snapshotsOpen = true"
      />
    </div>
    <StockAdjustmentsTable :key="tableKey" :can-confirm="canConfirm" />
    <StockAdjustmentSnapshotsDialog
      v-if="canConfirm"
      v-model="snapshotsOpen"
      @changed="tableKey++"
    />
  </div>
</template>

<script setup lang="ts">
import StockAdjustmentSnapshotsDialog from '@/components/stock-adjustment/StockAdjustmentSnapshotsDialog.vue'
import StockAdjustmentsTable from '@/components/stock-adjustment/StockAdjustmentsTable.vue'
import { useCanConfirmAdjustments } from '@/composables/use-stock-adjustment'
import { onMounted, ref } from 'vue'

const { canConfirm, load } = useCanConfirmAdjustments()
const snapshotsOpen = ref(false)
// bumped to refetch the table (a snapshot links adjustments)
const tableKey = ref(0)

onMounted(load)
</script>
