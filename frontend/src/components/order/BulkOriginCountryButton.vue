<template>
  <DocumentMenuItem
    icon="sym_o_public"
    label="Země původu pro vše"
    :disable="disabled"
    data-test="bulk-origin-country"
  />
</template>

<script setup lang="ts">
import DocumentMenuItem from '@/components/document/DocumentMenuItem.vue'

defineProps<{ disabled?: boolean }>()
</script>
