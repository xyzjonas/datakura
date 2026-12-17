<template>
  <ConfirmDialog
    v-model:show="show"
    title="Potvrdit fakturu"
    confirm-label="Potvrdit"
    :confirm-disabled="!date"
    @confirm="$emit('confirm')"
  >
    <q-input
      v-model="date"
      outlined
      type="date"
      label="Datum zdanitelného plnění (DUZP)"
      data-test="confirm-duzp"
    />
  </ConfirmDialog>
</template>

<script setup lang="ts">
import ConfirmDialog from '@/components/ConfirmDialog.vue'

const show = defineModel<boolean>('show', { default: false })
const date = defineModel<string>('date', { required: true })

defineEmits<{ (e: 'confirm'): void }>()
</script>
