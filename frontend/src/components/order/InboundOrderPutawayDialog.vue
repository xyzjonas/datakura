<template>
  <ConfirmDialog
    v-model:show="show"
    title="Potvrdit přechod do příjmu?"
    @confirm="$emit('confirm')"
  >
    <span>
      Objednávka přejde do stavu <InboundOrderStateBadge state="receiving" /> a následně bude
      založena příjemka.
    </span>
    <PrintReceiptOption v-model="print" />
  </ConfirmDialog>
</template>

<script setup lang="ts">
import ConfirmDialog from '../ConfirmDialog.vue'
import PrintReceiptOption from '../warehouse/PrintReceiptOption.vue'
import InboundOrderStateBadge from './InboundOrderStateBadge.vue'

const show = defineModel<boolean>('show', { default: false })
const print = defineModel<boolean | null>('print', { default: null })

defineEmits<{
  (e: 'confirm'): void
}>()
</script>

<style lang="scss" scoped></style>
