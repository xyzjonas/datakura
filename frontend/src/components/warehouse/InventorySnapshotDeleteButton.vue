<template>
  <q-btn
    flat
    color="negative"
    icon="sym_o_delete"
    label="Smazat"
    :loading="loading"
    @click="showDialog = true"
  />
  <ConfirmDialog
    v-model:show="showDialog"
    title="Smazat stav skladu"
    confirm-label="smazat"
    confirm-color="negative"
    @confirm="remove"
  >
    Opravdu smazat stav skladu #{{ snapshotId }}? Tuto akci nelze vrátit zpět.
  </ConfirmDialog>
</template>

<script setup lang="ts">
import { warehouseApiRoutesAnalyticsDeleteInventorySnapshot } from '@/client'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import { useApi } from '@/composables/use-api'
import { ref } from 'vue'

const props = defineProps<{ snapshotId: number }>()
const emit = defineEmits<{ deleted: [] }>()

const { onResponse } = useApi()
const showDialog = ref(false)
const loading = ref(false)

const remove = async () => {
  loading.value = true
  try {
    const response = await warehouseApiRoutesAnalyticsDeleteInventorySnapshot({
      path: { snapshot_id: props.snapshotId },
    })
    if (onResponse(response)) {
      emit('deleted')
    }
  } finally {
    loading.value = false
  }
}
</script>
