<template>
  <div class="flex flex-col gap-2">
    <q-input
      ref="inputRef"
      v-model="text"
      outlined
      autofocus
      autocomplete="off"
      :label="label"
      :placeholder="placeholder"
      :loading="loading"
      :inputmode="keyboard ? 'text' : 'none'"
      enterkeyhint="done"
      input-class="text-xl font-mono"
      class="scan-input"
      :error="!!error"
      hide-bottom-space
      no-error-icon
      data-test="scan-input"
      @keydown.enter.prevent="submit"
      @blur="onBlur"
    >
      <template #prepend>
        <q-icon name="sym_o_barcode_scanner" size="32px" color="primary" />
      </template>
      <template #append>
        <q-btn
          flat
          round
          size="md"
          icon="sym_o_keyboard"
          :color="keyboard ? 'primary' : 'grey-7'"
          aria-label="Ruční zadání"
          data-test="scan-keyboard-toggle"
          @click="toggleKeyboard"
        />
      </template>
    </q-input>

    <div
      v-if="error"
      role="alert"
      class="flex items-start gap-2 rounded bg-red-1 text-negative p-3"
      data-test="scan-error"
    >
      <q-icon name="sym_o_error" size="28px" class="flex-none" />
      <span class="text-base font-bold break-words min-w-0">{{ error }}</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

/**
 * The scanner "keyboard wedge" input: always focused, soft keyboard suppressed (the
 * keyboard button enables manual typing), emits `scan` with the trimmed code and clears
 * itself so the next scan can follow right away.
 */
const props = withDefaults(
  defineProps<{
    label?: string
    placeholder?: string
    loading?: boolean
    /** scanners that send no Enter suffix: submit after this many ms of silence (0 = off) */
    debounce?: number
  }>(),
  { label: 'Naskenujte kód', placeholder: undefined, debounce: 0 },
)

const emit = defineEmits<{ (e: 'scan', code: string): void }>()

/** error to display, cleared automatically as soon as the next scan starts */
const error = defineModel<string | null>('error', { default: null })

const text = ref('')
const keyboard = ref(false)
const inputRef = ref<{ focus: () => void; $el: HTMLElement } | null>(null)

let timer: ReturnType<typeof setTimeout> | null = null
const clearTimer = () => {
  if (timer) clearTimeout(timer)
  timer = null
}

const submit = () => {
  clearTimer()
  const code = text.value.trim()
  if (!code) return
  text.value = ''
  emit('scan', code)
}

watch(text, (value) => {
  if (value) error.value = null
  clearTimer()
  if (value && props.debounce > 0 && !keyboard.value) {
    timer = setTimeout(submit, props.debounce)
  }
})

const focus = () => inputRef.value?.focus()

// every fire-and-forget timeout is tracked so none outlives the component
const timeouts = new Set<ReturnType<typeof setTimeout>>()
const later = (fn: () => void, ms: number) => {
  const handle = setTimeout(() => {
    timeouts.delete(handle)
    fn()
  }, ms)
  timeouts.add(handle)
}

// keep the scanner input focused - unless the user moved to another field on purpose
const onBlur = () => {
  if (keyboard.value) return
  later(() => {
    const active = document.activeElement
    if (!active || active === document.body) focus()
  }, 150)
}

const toggleKeyboard = () => {
  keyboard.value = !keyboard.value
  // the soft keyboard follows the focus - re-focus to apply the new inputmode
  later(() => {
    ;(document.activeElement as HTMLElement | null)?.blur()
    focus()
  }, 0)
}

/** the dialog slide-in animation (and Quasar's own dialog focusing) finishes after this */
const DIALOG_SETTLE_MS = 350

// the native `autofocus` fires on mount only and Quasar dialogs take the focus back while
// opening: focus right away and once more when the dialog has settled - unless the user
// (or a sibling input) took the focus on purpose in the meantime
const isFocusFree = () => !(document.activeElement instanceof HTMLInputElement)

onMounted(() => {
  void nextTick(focus)
  later(() => {
    if (isFocusFree()) focus()
  }, DIALOG_SETTLE_MS)
})

onBeforeUnmount(() => {
  clearTimer()
  timeouts.forEach(clearTimeout)
  timeouts.clear()
})

defineExpose({ focus })
</script>
