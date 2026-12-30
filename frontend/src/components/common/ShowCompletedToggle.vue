<template>
  <q-toggle v-model="showCompleted" color="primary" size="sm" data-test="show-completed">
    <span class="text-xs">Zobrazit dokončené</span>
  </q-toggle>
</template>

<script setup lang="ts">
const showCompleted = defineModel<boolean>({ default: false })
</script>
