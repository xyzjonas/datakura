<template>
  <q-editor
    ref="editor"
    v-model="model"
    :toolbar="toolbar"
    :definitions="definitions"
    min-height="10rem"
    class="rounded-md"
  />
</template>

<script setup lang="ts">
import type { QEditor } from 'quasar'
import { ref } from 'vue'

const model = defineModel<string>({ required: true })
const editor = ref<QEditor | null>(null)

const toolbar = [
  ['bold', 'italic', 'underline'],
  [
    {
      label: 'Styl textu',
      icon: 'format_size',
      fixedLabel: true,
      fixedIcon: true,
      list: 'no-icons',
      options: ['p', 'h2', 'h3'],
    },
  ],
  ['unordered', 'ordered'],
  ['link', 'removeFormat'],
]
const definitions = {
  p: { tip: 'Odstavec', label: 'Odstavec' },
  h2: { tip: 'Nadpis', label: 'Nadpis' },
  h3: { tip: 'Podnadpis', label: 'Podnadpis' },
}

/** Inserts text (e.g. a `{placeholder}`) at the caret */
const insertText = (text: string) => {
  editor.value?.focus()
  editor.value?.runCmd('insertText', text)
}

defineExpose({ insertText })
</script>
