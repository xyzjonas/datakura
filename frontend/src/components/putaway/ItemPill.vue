<template>
  <span
    :class="[
      'inline-flex items-center gap-1 h-6 px-3 rounded-full text-xs font-medium whitespace-nowrap',
      variantClasses[variant],
    ]"
  >
    <q-icon v-if="icon" :name="icon" size="14px" />
    <slot />
  </span>
</template>

<script setup lang="ts">
export type ItemPillVariant = 'neutral' | 'outline' | 'info' | 'danger' | 'warning'

withDefaults(
  defineProps<{
    variant?: ItemPillVariant
    icon?: string
  }>(),
  { variant: 'neutral' },
)

const variantClasses: Record<ItemPillVariant, string> = {
  neutral: 'bg-[#f1f5f9] text-[#475569]',
  outline: 'border border-solid border-[#cbd5e1] text-[#475569]',
  info: 'bg-[#dbeafe] text-[#1d4ed8]',
  danger: 'bg-[#fee2e2] text-[#d92b2b]',
  warning: 'bg-[#fef3c7] text-[#b45309]',
}
</script>
