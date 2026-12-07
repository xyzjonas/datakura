<template>
  <ForegroundPanel no-padding class="flex flex-col">
    <template #header>
      <div class="flex justify-between items-center w-full">
        <span class="text-muted">{{ title }}</span>
        <q-btn
          flat
          round
          dense
          size="sm"
          icon="edit"
          :data-test="`edit-${testId}`"
          :aria-label="`Upravit ${title}`"
          @click="emit('edit')"
        />
      </div>
    </template>
    <div class="p-4 flex flex-col gap-3">
      <slot />
    </div>
  </ForegroundPanel>
</template>

<script setup lang="ts">
import ForegroundPanel from '@/components/ForegroundPanel.vue'

defineProps<{ title: string; testId: string }>()
const emit = defineEmits<{ (e: 'edit'): void }>()
</script>
