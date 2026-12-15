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
  ['h2', 'h3', 'unordered', 'ordered'],
  ['link', 'removeFormat'],
]
const definitions = {
  h2: { tip: 'Nadpis', label: 'H2', cmd: 'formatBlock', param: 'H2' },
  h3: { tip: 'Podnadpis', label: 'H3', cmd: 'formatBlock', param: 'H3' },
}

/** Inserts text (e.g. a `{placeholder}`) at the caret */
const insertText = (text: string) => {
  editor.value?.focus()
  editor.value?.runCmd('insertText', text)
}

defineExpose({ insertText })
</script>
