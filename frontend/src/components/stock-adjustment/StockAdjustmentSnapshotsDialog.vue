<template>
  <q-dialog v-model="show" position="right" full-height>
    <q-card class="w-[560px] max-w-full">
      <q-card-section class="flex items-center justify-between">
        <div class="text-lg font-semibold">Uzávěrky korekcí</div>
        <q-btn icon="sym_o_close" flat round dense v-close-popup />
      </q-card-section>

      <q-card-section class="flex flex-col gap-2">
        <div class="text-sm text-muted">
          Souhrn potvrzených korekcí za zvolené období (např. rok) podle produktů.
        </div>
        <div class="flex items-center gap-2 flex-wrap">
          <DateRangeFilter v-model="range" placeholder="Období" />
          <q-btn
            unelevated
            color="primary"
            label="Vytvořit uzávěrku"
            :disable="!range.from || !range.to"
            :loading="saving"
            data-test="snapshot-create"
            @click="create"
          />
        </div>
      </q-card-section>

      <q-card-section v-if="!snapshots.length" class="text-muted"
        >Zatím žádné uzávěrky.</q-card-section
      >
      <q-card-section v-for="(snapshot, index) in snapshots" :key="snapshot.id" class="pt-0">
        <q-expansion-item
          dense
          bordered
          :label="`${snapshot.period_from} – ${snapshot.period_to}`"
          :caption="`${snapshot.adjustments_count} korekcí, hodnota ${snapshot.total_value}`"
          data-test="snapshot"
        >
          <q-markup-table flat dense>
            <thead>
              <tr>
                <th class="text-left">Produkt</th>
                <th class="text-right">Příjem</th>
                <th class="text-right">Výdej</th>
                <th class="text-right">Celkem</th>
                <th class="text-right">Hodnota</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="line in snapshot.lines" :key="line.product_id">
                <td>{{ line.code }} - {{ line.name }}</td>
                <td class="text-right">{{ parseFloat(line.increase) }}</td>
                <td class="text-right">{{ parseFloat(line.decrease) }}</td>
                <td class="text-right">{{ parseFloat(line.net) }}</td>
                <td class="text-right">{{ line.value }}</td>
              </tr>
            </tbody>
          </q-markup-table>
          <div v-if="index === 0" class="p-2 flex justify-end">
            <q-btn
              flat
              dense
              color="negative"
              icon="sym_o_delete"
              label="Smazat poslední uzávěrku"
              data-test="snapshot-delete"
              @click="remove(snapshot.id)"
            />
          </div>
        </q-expansion-item>
      </q-card-section>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesStockAdjustmentsCreateStockAdjustmentSnapshot,
  warehouseApiRoutesStockAdjustmentsDeleteStockAdjustmentSnapshot,
  warehouseApiRoutesStockAdjustmentsListStockAdjustmentSnapshots,
  type StockAdjustmentSnapshotSchema,
} from '@/client'
import DateRangeFilter from '@/components/common/DateRangeFilter.vue'
import { useApi } from '@/composables/use-api'
import { ref, watch } from 'vue'

const show = defineModel<boolean>({ default: false })
const emit = defineEmits<{ (e: 'changed'): void }>()

const { onResponse } = useApi()

const snapshots = ref<StockAdjustmentSnapshotSchema[]>([])
const range = ref<{ from: string | null; to: string | null }>({ from: null, to: null })
const saving = ref(false)

const load = async () => {
  snapshots.value =
    onResponse(await warehouseApiRoutesStockAdjustmentsListStockAdjustmentSnapshots())?.data ?? []
}

watch(show, (open) => open && load(), { immediate: true })

const create = async () => {
  if (!range.value.from || !range.value.to) return
  saving.value = true
  try {
    const response = await warehouseApiRoutesStockAdjustmentsCreateStockAdjustmentSnapshot({
      body: {
        period_from: range.value.from.replace(/\//g, '-'),
        period_to: range.value.to.replace(/\//g, '-'),
      },
    })
    if (onResponse(response)) {
      await load()
      emit('changed')
    }
  } finally {
    saving.value = false
  }
}

const remove = async (id: number) => {
  const response = await warehouseApiRoutesStockAdjustmentsDeleteStockAdjustmentSnapshot({
    path: { snapshot_id: id },
  })
  if (onResponse(response)) {
    await load()
    emit('changed')
  }
}
</script>
