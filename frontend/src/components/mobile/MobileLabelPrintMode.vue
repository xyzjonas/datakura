<template>
  <div class="flex flex-col gap-3" data-test="label-print-mode">
    <div class="flex items-center gap-2">
      <div class="text-lg font-bold flex-1">Tisk štítků</div>
      <q-btn
        flat
        no-caps
        icon="sym_o_close"
        label="Zavřít"
        data-test="print-mode-close"
        @click="$emit('close')"
      />
    </div>

    <ScanInput
      ref="scanRef"
      v-model:error="error"
      label="Naskenujte čárový kód"
      :loading="busy"
      @scan="onScan"
    />

    <div class="rounded border p-3 flex flex-col gap-1">
      <div class="text-sm text-muted">
        Vytištěno: <b data-test="printed-count">{{ printed }}</b>
      </div>
      <div v-if="last" class="text-base font-bold break-words" data-test="last-printed">
        {{ last }}
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import type { OutboundWarehouseOrderSchema } from '@/client'
import { useBeep } from '@/composables/use-beep'
import { usePrint } from '@/composables/use-print'
import { sameCode } from '@/utils/scan-classifier'
import { computed, nextTick, ref } from 'vue'
import ScanInput from './ScanInput.vue'

const props = defineProps<{ order: OutboundWarehouseOrderSchema }>()
defineEmits<{ (e: 'close'): void }>()

const { printBarcode } = usePrint()
const { beep } = useBeep()

const scanRef = ref<InstanceType<typeof ScanInput> | null>(null)
const error = ref<string | null>(null)
const busy = ref(false)
const printed = ref(0)
const last = ref('')

// only picked items (assigned a warehouse item) with a barcode can be labelled
const labelable = computed(() =>
  props.order.order_items.filter((i) => !i.pending && !!i.warehouse_item?.primary_barcode),
)

const refocus = () => void nextTick(() => scanRef.value?.focus())

const onScan = async (code: string) => {
  const item = labelable.value.find((i) => sameCode(i.warehouse_item?.primary_barcode, code))
  if (!item) {
    beep('error')
    error.value = `Kód ${code} nepatří k vychystané položce výdejky`
    refocus()
    return
  }
  beep('ok')
  busy.value = true
  try {
    const done = await printBarcode(
      item.warehouse_item!.primary_barcode!,
      item.product.name,
      undefined,
      { gate: 'issue_note', recordCode: props.order.code, itemId: item.id },
    )
    if (done) {
      printed.value++
      last.value = item.product.name
      beep('ok')
    } else {
      beep('error')
      error.value = 'Štítek se nepodařilo vytisknout'
    }
  } catch {
    beep('error')
    error.value = 'Štítek se nepodařilo vytisknout'
  } finally {
    busy.value = false
    refocus()
  }
}
</script>
