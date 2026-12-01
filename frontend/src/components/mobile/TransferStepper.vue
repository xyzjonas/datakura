<template>
  <div class="flex items-center gap-2 flex-nowrap" data-test="transfer-stepper">
    <div class="flex items-center gap-1 flex-none">
      <template v-for="(_, index) in steps" :key="index">
        <span
          :class="[
            'flex items-center justify-center w-7 h-7 rounded-full text-sm font-bold flex-none',
            index < current
              ? 'bg-positive text-white'
              : index === current
                ? 'bg-primary text-white'
                : 'bg-gray-3 text-gray-7',
          ]"
        >
          <q-icon v-if="index < current" name="sym_o_check" size="18px" />
          <template v-else>{{ index + 1 }}</template>
        </span>
        <span v-if="index < steps.length - 1" class="w-3 h-0.5 bg-gray-4 flex-none" />
      </template>
    </div>
    <span class="text-base font-semibold truncate min-w-0" data-test="stepper-label">
      {{ steps[current] }}
    </span>
  </div>
</template>

<script setup lang="ts">
defineProps<{ steps: string[]; current: number }>()
</script>
