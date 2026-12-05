<template>
  <q-icon
    v-if="state"
    :name="state === 'failed' ? 'sym_o_error' : 'sym_o_cloud_off'"
    :color="state === 'failed' ? 'negative' : 'warning'"
    size="sm"
    :data-testid="`pending-write-${state}`"
  >
    <q-tooltip>{{
      state === 'failed'
        ? 'Změna byla odmítnuta serverem - zkontrolujte frontu změn'
        : 'Změna čeká ve frontě na odeslání'
    }}</q-tooltip>
  </q-icon>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useWriteQueue } from '@/composables/use-write-queue'

/** Entity tag, e.g. `warehouse-order:CODE`, `inbound-item:12`, `outbound-item:9`, `warehouse-item:7` */
const props = defineProps<{ subject: string }>()

const { subjectState } = useWriteQueue()
const state = computed(() => subjectState(props.subject))
</script>
