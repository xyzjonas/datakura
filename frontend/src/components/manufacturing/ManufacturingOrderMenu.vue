<template>
  <DocumentActionsMenu v-if="cancellable">
    <template #danger>
      <DocumentMenuItem
        danger
        icon="sym_o_close"
        label="Zrušit"
        data-test="cancel-order"
        @click="emit('cancel')"
      />
    </template>
  </DocumentActionsMenu>
</template>

<script setup lang="ts">
import DocumentActionsMenu from '@/components/document/DocumentActionsMenu.vue'
import DocumentMenuItem from '@/components/document/DocumentMenuItem.vue'

defineProps<{ cancellable: boolean }>()

const emit = defineEmits<{ (e: 'cancel'): void }>()
</script>
