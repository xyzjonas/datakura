<template>
  <DocumentMenuItem
    v-if="selection"
    icon="sym_o_assignment_return"
    :label="selection.active.value ? 'Zrušit vratku' : 'Vratka'"
    :disable="disabled"
    data-test="return-toggle"
    @click="selection.active.value ? selection.reset() : (selection.active.value = true)"
  >
    <q-tooltip>Přijmout zboží zpět od zákazníka</q-tooltip>
  </DocumentMenuItem>
</template>

<script setup lang="ts">
import DocumentMenuItem from '@/components/document/DocumentMenuItem.vue'
import { useReturnSelection } from '@/composables/use-return-selection'

defineProps<{ disabled?: boolean }>()

const selection = useReturnSelection()
</script>
