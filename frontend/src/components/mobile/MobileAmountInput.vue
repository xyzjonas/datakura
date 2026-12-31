<template>
  <div class="flex flex-col gap-2">
    <div class="flex items-stretch gap-2">
      <q-btn
        unelevated
        square
        color="grey-3"
        text-color="dark"
        icon="sym_o_remove"
        class="w-14 flex-none"
        aria-label="Méně"
        data-test="amount-minus"
        :disable="current <= min"
        @click="change(-1)"
      />
      <q-input
        v-model.number="model"
        type="number"
        inputmode="decimal"
        outlined
        autofocus
        :step="step"
        :min="min"
        :max="max"
        :error="!!message"
        no-error-icon
        hide-bottom-space
        class="flex-1 min-w-0"
        input-class="text-center text-3xl font-bold"
        data-test="amount-input"
      >
        <template v-if="unit" #hint>
          <span class="text-base text-gray-6">{{ unit }}</span>
        </template>
      </q-input>
      <q-btn
        unelevated
        square
        color="grey-3"
        text-color="dark"
        icon="sym_o_add"
        class="w-14 flex-none"
        aria-label="Více"
        data-test="amount-plus"
        :disable="max !== undefined && current >= max"
        @click="change(1)"
      />
    </div>

    <div class="flex gap-2">
      <q-btn
        v-if="suggested !== undefined"
        outline
        no-caps
        color="primary"
        class="flex-1 min-w-0"
        :label="`Potřeba ${suggested}`"
        data-test="amount-suggested"
        @click="model = suggested"
      />
      <q-btn
        v-if="max !== undefined"
        outline
        no-caps
        color="primary"
        class="flex-1 min-w-0"
        :label="`Max ${max}`"
        data-test="amount-max"
        @click="model = max"
      />
    </div>

    <div v-if="message" class="text-negative text-base font-bold" data-test="amount-error">
      {{ message }}
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

/** Big thumb-friendly number stepper with "max" / "needed" shortcuts. */
const model = defineModel<number | null>({ default: null })

const props = withDefaults(
  defineProps<{
    max?: number
    min?: number
    step?: number
    unit?: string
    /** the amount the order asks for - one tap to use it */
    suggested?: number
    /** the minimum itself is a valid value (e.g. a counted amount of 0) */
    allowMin?: boolean
  }>(),
  { max: undefined, min: 0, step: 1, unit: undefined, suggested: undefined, allowMin: false },
)

const current = computed(() => Number(model.value) || 0)

const message = computed(() => {
  if (model.value === null || (model.value as unknown) === '') return null
  if (current.value < props.min || (!props.allowMin && current.value === props.min))
    return 'Množství musí být kladné'
  if (props.max !== undefined && current.value > props.max) return `Maximálně ${props.max}`
  return null
})

const change = (direction: 1 | -1) => {
  const next = Math.round((current.value + direction * props.step) * 1000) / 1000
  const bounded = Math.max(props.min, props.max === undefined ? next : Math.min(props.max, next))
  model.value = bounded
}
</script>
