<template>
  <q-icon
    v-if="codes?.length"
    name="sym_o_warning"
    color="negative"
    size="xs"
    data-test="duplicate-code-badge"
  >
    <q-tooltip>Stejné číslo objednávky už je použito: {{ codes.join(', ') }}</q-tooltip>
  </q-icon>
</template>

<script setup lang="ts">
defineProps<{
  codes?: string[]
}>()
</script>
