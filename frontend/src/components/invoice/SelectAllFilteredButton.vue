<template>
  <div
    class="flex items-center gap-2 rounded bg-blue-50 px-3 py-1 text-sm"
    data-test="select-all-banner"
  >
    <template v-if="allFiltered">
      <span>Vybráno všech {{ count }} filtrovaných faktur.</span>
      <q-btn flat dense no-caps color="primary" label="Zrušit výběr" @click="allFiltered = false" />
    </template>
    <template v-else>
      <span>Vybrána celá stránka.</span>
      <q-btn
        flat
        dense
        no-caps
        color="primary"
        :label="`Vybrat všechny filtrované (${count})`"
        data-test="select-all-filtered"
        @click="allFiltered = true"
      />
    </template>
  </div>
</template>

<script setup lang="ts">
defineProps<{ /** all invoices matching the current filter */ count: number }>()

const allFiltered = defineModel<boolean>({ required: true })
</script>
