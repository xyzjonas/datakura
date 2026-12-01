<template>
  <div v-if="pages > 1" class="flex items-center gap-2">
    <q-btn
      unelevated
      color="primary"
      icon="sym_o_chevron_left"
      class="w-16"
      size="lg"
      aria-label="Předchozí strana"
      :disable="page <= 1"
      @click="page--"
    />
    <div class="flex-1 text-center text-base font-semibold">{{ page }} / {{ pages }}</div>
    <q-btn
      unelevated
      color="primary"
      icon="sym_o_chevron_right"
      class="w-16"
      size="lg"
      aria-label="Další strana"
      :disable="page >= pages"
      @click="page++"
    />
  </div>
</template>

<script setup lang="ts">
const page = defineModel<number>({ required: true })

defineProps<{ pages: number }>()
</script>
