<template>
  <q-item
    v-close-popup
    clickable
    :disable="disable"
    :class="danger ? 'text-negative' : ''"
    @click="emit('click')"
  >
    <q-item-section v-if="icon" avatar class="min-w-0 pr-3">
      <q-icon :name="icon" size="20px" :color="danger ? 'negative' : undefined" />
    </q-item-section>
    <q-item-section>{{ label }}</q-item-section>
    <slot />
  </q-item>
</template>

<script setup lang="ts">
defineProps<{
  label: string
  icon?: string
  danger?: boolean
  disable?: boolean
}>()

const emit = defineEmits<{ (e: 'click'): void }>()
</script>
