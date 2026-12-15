<template>
  <q-dialog
    v-model="show"
    maximized
    :persistent="persistent"
    transition-show="slide-up"
    transition-hide="slide-down"
  >
    <q-card class="flex flex-col h-[100dvh] w-full max-w-full rounded-none overflow-hidden">
      <div class="flex items-center gap-1 px-1 py-1 border-b flex-none">
        <q-btn
          flat
          round
          size="lg"
          :icon="back ? 'sym_o_arrow_back' : 'sym_o_close'"
          :aria-label="back ? 'Zpět' : 'Zavřít'"
          @click="back ? $emit('back') : (show = false)"
        />
        <div class="min-w-0 flex-1">
          <div class="text-lg font-bold leading-tight truncate">{{ title }}</div>
          <div v-if="subtitle" class="text-xs text-muted leading-tight truncate">
            {{ subtitle }}
          </div>
        </div>
        <slot name="header-side" />
      </div>

      <div
        class="flex-1 min-h-0 overflow-y-auto overflow-x-auto p-3 flex flex-col gap-3 flex-nowrap"
      >
        <slot />
      </div>

      <div v-if="$slots.footer" class="flex-none flex flex-col gap-2 p-3 border-t">
        <slot name="footer" />
      </div>
      <q-inner-loading :showing="loading" />
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
/**
 * Full-screen flow container for handheld scanners: fixed header with a big back/close
 * button, scrolling body (never overflows horizontally) and a pinned footer for the actions.
 */
const show = defineModel<boolean>('show', { default: false })

defineProps<{
  title: string
  subtitle?: string
  /** replaces the close button with a back arrow (emits `back`) */
  back?: boolean
  loading?: boolean
  persistent?: boolean
}>()

defineEmits<{ (e: 'back'): void }>()
</script>
