<template>
  <q-dialog v-model="showDialog" persistent>
    <q-card class="w-[95vw] max-w-6xl">
      <div class="p-4 flex flex-col gap-3">
        <div class="w-full flex justify-between items-center">
          <span class="text-2xl uppercase">Kontrola kvality</span>
          <q-btn flat round icon="close" data-test="close" @click="close" />
        </div>
        <q-inner-loading :showing="loading" />
        <template v-if="table">
          <ManufacturingInspectionTable v-model="table" />
          <div class="flex gap-2 justify-end">
            <q-btn
              v-if="exists"
              flat
              color="negative"
              label="smazat tabulku"
              data-test="delete"
              @click="removeDialog = true"
            />
            <q-btn
              flat
              label="zahodit změny"
              :disable="!isDirty"
              data-test="discard"
              @click="reset"
            />
            <q-btn
              unelevated
              color="primary"
              label="uložit"
              :disable="!isDirty || hasBlankColumn"
              data-test="save"
              @click="save"
            />
          </div>
        </template>
      </div>
    </q-card>
  </q-dialog>

  <ConfirmDialog v-model:show="removeDialog" title="Smazat tabulku" @confirm="remove">
    Opravdu smazat celou tabulku kontroly kvality?
  </ConfirmDialog>
  <ConfirmDialog
    v-model:show="discardDialog"
    title="Neuložené změny"
    confirm-label="zahodit"
    confirm-color="negative"
    @confirm="closeNow"
  >
    Neuložené změny budou zahozeny.
  </ConfirmDialog>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesManufacturingOrdersDeleteItemInspection,
  warehouseApiRoutesManufacturingOrdersGetItemInspection,
  warehouseApiRoutesManufacturingOrdersSaveItemInspection,
  type ManufacturingInspectionDataSchema,
} from '@/client'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import { useApi } from '@/composables/use-api'
import { useUnsavedChangesGuard } from '@/composables/use-unsaved-changes-guard'
import { computed, ref, watch } from 'vue'
import { normalizeTable, type InspectionTable } from './inspection-table'
import ManufacturingInspectionTable from './ManufacturingInspectionTable.vue'

const props = defineProps<{ orderCode: string; itemId: number }>()
const showDialog = defineModel<boolean>('show', { default: false })
const emit = defineEmits<{
  (e: 'changed', status: ManufacturingInspectionDataSchema['status'] | null): void
}>()

const { onResponse } = useApi()

const loading = ref(false)
const exists = ref(false)
const table = ref<InspectionTable>()
const saved = ref('')
const removeDialog = ref(false)
const discardDialog = ref(false)

const serialize = (value: InspectionTable | undefined) => JSON.stringify(value ?? null)
const isDirty = computed(() => serialize(table.value) !== saved.value)
const hasBlankColumn = computed(() => !!table.value?.columns.some((name) => !name.trim()))
useUnsavedChangesGuard(isDirty)

const apply = (data: ManufacturingInspectionDataSchema | null | undefined) => {
  exists.value = !!data
  table.value = data
    ? { columns: [...data.columns], rows: data.rows.map((row) => [...row]) }
    : { columns: [], rows: [] }
  saved.value = serialize(table.value)
}

const reset = () => {
  table.value = JSON.parse(saved.value)
}

const load = async () => {
  table.value = undefined
  loading.value = true
  try {
    const res = await warehouseApiRoutesManufacturingOrdersGetItemInspection({
      path: { order_code: props.orderCode, item_id: props.itemId },
    })
    const body = onResponse(res)
    if (body) apply(body.data)
  } finally {
    loading.value = false
  }
}

watch(showDialog, (open) => open && load(), { immediate: true })

const save = async () => {
  if (!table.value || hasBlankColumn.value) return
  const res = await warehouseApiRoutesManufacturingOrdersSaveItemInspection({
    path: { order_code: props.orderCode, item_id: props.itemId },
    body: normalizeTable(table.value),
  })
  const body = onResponse(res)
  if (body) {
    apply(body.data)
    emit('changed', body.data?.status ?? null)
  }
}

const remove = async () => {
  const res = await warehouseApiRoutesManufacturingOrdersDeleteItemInspection({
    path: { order_code: props.orderCode, item_id: props.itemId },
  })
  if (onResponse(res)) {
    apply(null)
    emit('changed', null)
  }
}

const closeNow = () => {
  showDialog.value = false
}

const close = () => {
  if (isDirty.value) discardDialog.value = true
  else closeNow()
}
</script>
