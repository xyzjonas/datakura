<template>
  <q-dialog v-model="open" :persistent="running">
    <q-card class="w-full max-w-3xl">
      <q-card-section class="flex items-center gap-3">
        <h2 class="text-lg font-semibold uppercase">Korekce hodnoty skladu</h2>
        <q-space />
        <q-btn v-close-popup flat round dense icon="sym_o_close" :disable="running" />
      </q-card-section>

      <q-card-section class="flex flex-col gap-3">
        <p class="text-sm text-muted">
          Nákupní ceny všech produktů skladem se rovnoměrně přepočítají tak, aby celková hodnota
          skladu odpovídala zadané hodnotě. Produkty s nulovou cenou nebo bez zásoby se nemění.
        </p>
        <q-input
          v-model.number="target"
          dense
          outlined
          type="number"
          min="0"
          step="any"
          label="Cílová hodnota skladu"
          :disable="running || finished"
          data-test="target"
          @keyup.enter="runPreview"
        />
        <q-btn
          outline
          color="primary"
          label="Náhled"
          :disable="!validTarget || running || finished"
          data-test="preview-btn"
          @click="runPreview"
        />

        <WarehouseValueCorrectionPreview v-if="currentPreview" :preview="currentPreview" />

        <q-banner v-if="!status" rounded class="bg-warning" data-test="warning">
          Přepíše nákupní ceny produktů. Změnu lze zpětně dohledat v audit logu a v záznamu korekce.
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
          <div v-else-if="status.result" class="flex flex-col gap-1 text-sm" data-test="result">
            <div>
              Hodnota skladu:
              {{ formatCurrency(status.result.value_before, status.result.currency) }} →
              <strong>{{
                formatCurrency(status.result.value_after, status.result.currency)
              }}</strong>
              (odchylka {{ formatCurrency(status.result.residual, status.result.currency) }})
            </div>
            <div>
              Upraveno: <strong>{{ status.result.updated }}</strong
              >, přeskočeno: <strong>{{ status.result.skipped }}</strong
              >, chyby:
              <strong :class="status.result.failed ? 'text-negative' : ''">{{
                status.result.failed
              }}</strong>
            </div>
          </div>
        </template>
      </q-card-section>

      <q-card-actions align="right">
        <q-btn v-close-popup flat label="Zavřít" :disable="running" />
        <q-btn
          unelevated
          color="primary"
          label="Opravit hodnotu"
          :disable="!canStart"
          :loading="running"
          data-test="start"
          @click="startCorrection"
        />
      </q-card-actions>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import WarehouseValueCorrectionPreview from '@/components/warehouse/WarehouseValueCorrectionPreview.vue'
import { useWarehouseValueCorrectionJob } from '@/composables/use-warehouse-value-correction-job'
import { formatCurrency } from '@/utils/format-number'
import { computed, ref, watch } from 'vue'

const open = defineModel<boolean>({ required: true })
const emit = defineEmits<{ corrected: [] }>()

const target = ref<number | null>(null)
const { preview, status, running, loadPreview, start, reset } = useWarehouseValueCorrectionJob()

const validTarget = computed(() => typeof target.value === 'number' && target.value >= 0)
const finished = computed(() => status.value?.state === 'succeeded')
// a preview of another target must not be confirmed
const currentPreview = computed(() =>
  preview.value && Number(preview.value.target_value) === target.value ? preview.value : null,
)
const canStart = computed(
  () => validTarget.value && !!currentPreview.value && !running.value && !finished.value,
)

const runPreview = async () => {
  if (validTarget.value && !running.value) {
    await loadPreview(target.value as number)
  }
}

const startCorrection = async () => {
  if (canStart.value) {
    await start(target.value as number)
  }
}

watch(open, (isOpen) => {
  if (!isOpen) {
    target.value = null
    reset()
  }
})

// the values behind the dialog need a refresh once the prices have changed
watch(
  () => status.value?.state,
  (state) => {
    if (state === 'succeeded') {
      emit('corrected')
    }
  },
)
</script>
