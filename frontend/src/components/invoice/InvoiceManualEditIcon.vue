<template>
  <q-icon name="sym_o_edit_note" color="warning" size="sm" class="cursor-pointer align-middle">
    <q-tooltip class="text-xs">Ručně upraveno</q-tooltip>
    <q-popup-proxy>
      <q-card class="p-3 max-w-80">
        <div class="text-lg font-bold text-warning mb-2">Ručně upravená faktura</div>
        <div class="text-sm">{{ MANUAL_EDIT_EXPLANATION }}</div>
      </q-card>
    </q-popup-proxy>
  </q-icon>
</template>

<script setup lang="ts">
import { MANUAL_EDIT_EXPLANATION } from './invoice-manual-edit'
</script>
