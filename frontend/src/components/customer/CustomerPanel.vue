<template>
  <ForegroundPanel no-padding class="flex flex-col">
    <div class="flex items-center justify-between px-4 py-2 border-b dark:border-dark-3">
      <h3 class="font-bold">{{ title }}</h3>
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
