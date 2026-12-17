<template>
  <q-dialog v-model="show">
    <q-card class="w-full max-w-md" data-test="undo-pick-dialog">
      <div class="p-4 flex flex-col gap-3">
        <div class="flex justify-between items-start gap-2">
          <span class="text-xl uppercase">Zrušit vychystání</span>
          <q-btn flat round icon="close" v-close-popup />
        </div>
        <div class="font-bold">{{ item.product.name }}</div>
        <div class="text-gray-6">
          Položka se vrátí na původní pozici ve skladu a řádek bude znovu k vychystání. Rezervace
          řádku se zruší (znovu ji lze naplánovat přepočtem itineráře nebo vybrat ručně). U rychlého
          prodeje se řádek navíc odstraní z výdejky i objednávky.
        </div>
        <q-btn
          unelevated
          color="negative"
          label="Potvrdit zrušení"
          class="h-[3rem] mt-2"
          :loading="loading"
          data-test="undo-pick-confirm"
          @click="confirm"
        />
      </div>
    </q-card>
  </q-dialog>

  <UndoPickLocationWarningDialog
    v-model:show="warning"
    :location-code="fallbackLocation"
    @hide="finish"
  />
</template>

<script setup lang="ts">
import { warehouseApiRoutesWarehouseUnassignOutboundWarehouseOrderItem } from '@/client/sdk.gen'
import type { OutboundWarehouseOrderItemSchema, OutboundWarehouseOrderSchema } from '@/client'
import { useApi } from '@/composables/use-api'
import { ref } from 'vue'
import UndoPickLocationWarningDialog from './UndoPickLocationWarningDialog.vue'

const props = defineProps<{
  warehouseOrderCode: string
  item: OutboundWarehouseOrderItemSchema
}>()

const emit = defineEmits<{
  (e: 'updated', order: OutboundWarehouseOrderSchema): void
}>()

const show = defineModel<boolean>('show', { default: false })

const { onResponse } = useApi()

const loading = ref(false)
const warning = ref(false)
const fallbackLocation = ref('')
// held back while the warning is open: the row (and this dialog) may vanish with the update
let pendingOrder: OutboundWarehouseOrderSchema | null = null

const finish = () => {
  if (!pendingOrder) return
  emit('updated', pendingOrder)
  pendingOrder = null
}

const confirm = async () => {
  loading.value = true
  try {
    const response = await warehouseApiRoutesWarehouseUnassignOutboundWarehouseOrderItem({
      path: { code: props.warehouseOrderCode, item_id: props.item.id },
    })
    const data = onResponse(response)
    if (!data?.data) return
    show.value = false
    pendingOrder = data.data.order
    if (data.data.location_fallback) {
      fallbackLocation.value = data.data.restored_location_code
      warning.value = true
    } else {
      finish()
    }
  } finally {
    loading.value = false
  }
}
</script>
