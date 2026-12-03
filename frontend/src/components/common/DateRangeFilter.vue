<template>
  <q-input
    :model-value="label"
    :label="placeholder"
    stack-label
    placeholder="Vyberte rozsah v kalendáři"
    input-class="cursor-pointer caret-transparent"
    readonly
    dense
    outlined
    class="min-w-[240px]"
  >
    <template #prepend>
      <q-icon name="sym_o_event" class="cursor-pointer" />
    </template>
    <q-popup-proxy cover transition-show="scale" transition-hide="scale">
      <q-date v-model="picked" range minimal mask="YYYY-MM-DD" first-day-of-week="1">
        <div class="flex justify-end">
          <q-btn v-close-popup flat color="primary" label="Zavřít" />
        </div>
      </q-date>
    </q-popup-proxy>
    <template #append>
      <q-icon
        v-if="model.from || model.to"
        name="sym_o_close"
        class="cursor-pointer"
        aria-label="Zrušit datum"
        @click.stop="model = { from: null, to: null }"
      >
        <q-tooltip>Všechna data</q-tooltip>
      </q-icon>
    </template>
  </q-input>
</template>

<script setup lang="ts">
import { computed } from 'vue'

type DateRange = { from: string | null; to: string | null }

withDefaults(defineProps<{ placeholder?: string }>(), { placeholder: 'Datum' })

/** Inclusive `YYYY-MM-DD` bounds; `null` = open ended. */
const model = defineModel<DateRange>({ required: true })

const label = computed(() => {
  const { from, to } = model.value
  if (!from && !to) return ''
  return `${from ?? '…'} – ${to ?? '…'}`
})

// q-date range gives a string for a single day, {from, to} otherwise
const picked = computed<string | { from: string; to: string } | null>({
  get() {
    const { from, to } = model.value
    if (from && to) return from === to ? from : { from, to }
    return from ?? to
  },
  set(val) {
    if (!val) {
      model.value = { from: null, to: null }
    } else if (typeof val === 'string') {
      model.value = { from: val, to: val }
    } else {
      model.value = { from: val.from, to: val.to }
    }
  },
})
</script>
