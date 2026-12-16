<template>
  <q-editor
    ref="editor"
    v-model="model"
    :toolbar="toolbar"
    :definitions="definitions"
    min-height="10rem"
    class="rich-text-editor rounded-md"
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

<style scoped>
/* Neutral "plain HTML" look for the edited content only (what the mail client shows),
   independent of the app styles (preflight resets, global typography). Scoped to the
   editor root, nothing leaks out. */
.rich-text-editor :deep(.q-editor__content) {
  font-family: Arial, Helvetica, sans-serif;
  font-size: 14px;
  line-height: 1.4;
  font-weight: normal;
  letter-spacing: normal;
  text-transform: none;
}
.rich-text-editor :deep(.q-editor__content p),
.rich-text-editor :deep(.q-editor__content div) {
  margin: 0 0 1em;
  font: inherit;
}
.rich-text-editor :deep(.q-editor__content h1),
.rich-text-editor :deep(.q-editor__content h2),
.rich-text-editor :deep(.q-editor__content h3),
.rich-text-editor :deep(.q-editor__content h4) {
  font-family: inherit;
  font-weight: bold;
  line-height: 1.25;
  letter-spacing: normal;
  margin: 0 0 0.6em;
}
.rich-text-editor :deep(.q-editor__content h2) {
  font-size: 1.5em;
}
.rich-text-editor :deep(.q-editor__content h3) {
  font-size: 1.17em;
}
.rich-text-editor :deep(.q-editor__content ul),
.rich-text-editor :deep(.q-editor__content ol) {
  margin: 0 0 1em;
  padding: 0 0 0 2em;
  list-style-position: outside;
}
.rich-text-editor :deep(.q-editor__content ul) {
  list-style-type: disc;
}
.rich-text-editor :deep(.q-editor__content ol) {
  list-style-type: decimal;
}
.rich-text-editor :deep(.q-editor__content li) {
  display: list-item;
  margin: 0;
  padding: 0;
}
.rich-text-editor :deep(.q-editor__content b),
.rich-text-editor :deep(.q-editor__content strong) {
  font-weight: bold;
}
.rich-text-editor :deep(.q-editor__content i),
.rich-text-editor :deep(.q-editor__content em) {
  font-style: italic;
}
.rich-text-editor :deep(.q-editor__content u) {
  text-decoration: underline;
}
.rich-text-editor :deep(.q-editor__content a) {
  color: #0000ee;
  text-decoration: underline;
  cursor: pointer;
}
.rich-text-editor :deep(.q-editor__content blockquote) {
  margin: 0 0 1em 1em;
  padding-left: 1em;
  border-left: 3px solid #ccc;
}
</style>
