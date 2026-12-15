<template>
  <q-dialog v-model="open" :persistent="running">
    <q-card class="w-full max-w-xl">
      <q-card-section class="flex items-center gap-3">
        <h2 class="text-lg font-semibold uppercase">Přepočet základních prodejních cen</h2>
        <q-space />
        <q-btn v-close-popup flat round dense icon="sym_o_close" :disable="running" />
      </q-card-section>

      <q-card-section class="flex flex-col gap-3">
        <p class="text-sm text-muted">
          Základní prodejní cena = nákupní cena × koeficient, zaokrouhleno na haléře. Týká se všech
          produktů odpovídajících aktuálním filtrům<span v-if="preview" data-test="count">
            ({{ preview.count }})</span
          >. Produkty s nulovou nákupní cenou se přeskočí.
        </p>
        <q-input
          v-model.number="coefficient"
          dense
          outlined
          type="number"
          min="0"
          max="1000"
          step="any"
          label="Koeficient"
          :disable="running || finished"
          data-test="coefficient"
        />
        <div v-if="preview?.example" class="text-sm" data-test="example">
          Např. {{ preview.example.code }}: {{ preview.example.purchase_price }} ×
          {{ preview.coefficient }} = {{ preview.example.old_base_price }} →
          <strong>{{ preview.example.new_base_price }}</strong>
        </div>
        <q-banner v-if="!status" rounded class="bg-warning/15" data-test="warning">
          Přepíše ručně nastavené základní ceny. Změnu lze dohledat pouze v auditním logu.
        </q-banner>

        <template v-if="status">
          <q-linear-progress
            :value="status.state === 'pending' ? undefined : (status.percent ?? 0) / 100"
            :indeterminate="status.state === 'pending'"
            rounded
            size="10px"
            data-test="progress"
          />
          <div v-if="status.state === 'running'" class="text-sm" data-test="progress-label">
            <strong>{{ status.percent ?? 0 }} %</strong>
            <span class="text-muted ml-2">
              {{ status.stage_done }} / {{ status.stage_total }} produktů
            </span>
          </div>
          <q-banner
            v-else-if="status.state === 'failed'"
            rounded
            class="bg-negative/15"
            data-test="error"
          >
            {{ status.error }}
          </q-banner>
          <ProductBasePriceResult v-else-if="status.result" :result="status.result" />
        </template>
      </q-card-section>

      <q-card-actions align="right">
        <q-btn v-close-popup flat label="Zavřít" :disable="running" />
        <q-btn
          unelevated
          color="primary"
          label="Přepočítat"
          :disable="!canStart"
          :loading="running"
          data-test="start"
          @click="startRecalculation"
        />
      </q-card-actions>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import ProductBasePriceResult from '@/components/product/ProductBasePriceResult.vue'
import {
  useProductBasePriceJob,
  type ProductBasePriceFilters,
} from '@/composables/use-product-base-price-job'
import { watchDebounced } from '@vueuse/core'
import { computed, ref, watch } from 'vue'

const props = defineProps<{ filters: ProductBasePriceFilters }>()
const open = defineModel<boolean>({ required: true })
const emit = defineEmits<{ recalculated: [] }>()

const MAX_COEFFICIENT = 1000

const coefficient = ref<number | null>(null)
const { preview, status, running, loadPreview, start, reset } = useProductBasePriceJob()

const validCoefficient = computed(
  () =>
    typeof coefficient.value === 'number' &&
    coefficient.value > 0 &&
    coefficient.value <= MAX_COEFFICIENT,
)
const finished = computed(() => status.value?.state === 'succeeded')
const canStart = computed(
  () => validCoefficient.value && !!preview.value?.count && !running.value && !finished.value,
)

// the first preview (no coefficient) tells the globally configured one
const loadInitial = async () => {
  const data = await loadPreview(props.filters)
  coefficient.value = data?.coefficient ?? null
}

watch(open, (isOpen) => {
  if (isOpen) {
    void loadInitial()
  } else {
    coefficient.value = null
    reset()
  }
})

watchDebounced(
  coefficient,
  (value) => {
    if (open.value && validCoefficient.value && value !== preview.value?.coefficient) {
      void loadPreview(props.filters, value)
    }
  },
  { debounce: 400 },
)

const startRecalculation = async () => {
  if (validCoefficient.value) {
    await start(props.filters, coefficient.value as number)
  }
}

// the list behind the dialog needs a refresh once the prices have changed
watch(
  () => status.value?.state,
  (state) => {
    if (state === 'succeeded') {
      emit('recalculated')
    }
  },
)
</script>
