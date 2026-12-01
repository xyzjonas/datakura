<template>
  <div
    class="grid w-full gap-5 grid-cols-1 sm:grid-cols-[repeat(var(--widget-cols),minmax(0,1fr))]"
    :style="{ '--widget-cols': columns }"
  >
    <slot />
  </div>
</template>

<script setup lang="ts">
defineProps<{
  columns: number
}>()
</script>
