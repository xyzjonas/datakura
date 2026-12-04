<template>
  <div
    class="sticky bottom-0 z-40 -mx-4 mt-5 flex items-center justify-between gap-4 border-t px-6 py-3 shadow-[0_-4px_12px_rgba(0,0,0,0.06)] light:bg-white dark:bg-dark-6"
    data-test="workflow-bar"
  >
    <div class="flex items-center gap-3">
      <span class="h-2.5 w-2.5 rounded-full bg-positive" />
      <div class="flex flex-col leading-tight">
        <span class="text-xs font-semibold uppercase tracking-wide text-muted">Aktuální krok</span>
        <span class="font-medium">{{ label }}</span>
      </div>
    </div>
    <div class="flex items-center gap-2">
      <slot />
    </div>
  </div>
</template>

<script setup lang="ts">
defineProps<{ label: string }>()
</script>
