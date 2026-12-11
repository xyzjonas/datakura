<template>
  <q-btn
    v-if="state === 'draft'"
    unelevated
    color="positive"
    icon="sym_o_order_approve"
    label="Potvrdit"
    :disable="!hasItems"
    data-test="confirm-order"
    @click="emit('confirm')"
  />
  <q-btn
    v-else-if="state === 'in_progress'"
    unelevated
    color="positive"
    icon="sym_o_check_circle"
    label="Dokončit"
    data-test="complete-order"
    @click="emit('complete')"
  />
</template>

<script setup lang="ts">
defineProps<{ state: string; hasItems: boolean }>()

const emit = defineEmits<{ (e: 'confirm'): void; (e: 'complete'): void }>()
</script>
