<template>
  <q-icon
    v-if="status"
    :name="status === 'sent' ? 'sym_o_mark_email_read' : 'sym_o_warning'"
    :color="status === 'sent' ? 'positive' : 'negative'"
    size="sm"
    class="align-middle"
    :data-test="`invoice-email-${status}`"
  >
    <q-tooltip class="text-xs">{{ TOOLTIPS[status] }}</q-tooltip>
  </q-icon>
</template>

<script setup lang="ts">
defineProps<{ status?: 'sent' | 'failed' | null }>()

const TOOLTIPS = {
  sent: 'Faktura byla odeslána e-mailem',
  failed: 'Odeslání faktury e-mailem selhalo',
}
</script>
