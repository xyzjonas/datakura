<template>
  <div class="flex items-baseline justify-between gap-3 text-sm" data-test="info-row">
    <span class="text-muted shrink-0">{{ label }}</span>
    <span class="font-medium text-right break-words min-w-0">
      <slot>{{ value || '—' }}</slot>
    </span>
  </div>
</template>

<script setup lang="ts">
defineProps<{ label: string; value?: string | number | null }>()
</script>
