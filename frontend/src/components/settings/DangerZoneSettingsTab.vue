<template>
  <div>
    <h1 class="mb-2">NEBEZPEČNÁ ZÓNA</h1>
    <p class="mb-5 text-muted max-w-3xl">
      Nevratné akce, dostupné pouze superuživatelům. Postupujte opatrně.
    </p>

    <div class="flex flex-col gap-8 max-w-5xl">
      <Suspense>
        <WarehousePurgeCard />
      </Suspense>
    </div>
  </div>
</template>

<script setup lang="ts">
import WarehousePurgeCard from './danger-zone/WarehousePurgeCard.vue'
</script>
