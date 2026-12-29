<template>
  <div class="flex flex-col gap-3 w-full">
    <div class="flex items-center">
      <h1 class="text-3xl font-bold">Pohyby zboží</h1>
    </div>
    <MovementsTable />
  </div>
</template>

<script setup lang="ts">
import MovementsTable from '@/components/movement/MovementsTable.vue'
</script>
