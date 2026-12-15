<template>
  <q-toggle v-model="includeAll" color="primary" size="sm" data-test="include-all">
    <span class="text-xs">Zobrazit vše</span>
  </q-toggle>
</template>

<script setup lang="ts">
const includeAll = defineModel<boolean>({ default: false })
</script>
