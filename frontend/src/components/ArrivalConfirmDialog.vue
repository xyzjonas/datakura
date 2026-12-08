<template>
  <ConfirmDialog
    v-model:show="show"
    title="Potvrdit příjezd zboží"
    :confirm-disabled="!location"
    @confirm="$emit('confirm')"
  >
    <div class="flex flex-col gap-4">
      <span>
        Příjemka bude označena jako <InboundWarehouseOrderStateBadge state="draft" /> a vytvoří se
        položky na zvoleném příjmovém místě.
      </span>
      <ReceivingLocationSelect v-model="location" />
    </div>
  </ConfirmDialog>
</template>

<script setup lang="ts">
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import ReceivingLocationSelect from '@/components/selects/ReceivingLocationSelect.vue'
import InboundWarehouseOrderStateBadge from '@/components/putaway/InboundWarehouseOrderStateBadge.vue'

const show = defineModel<boolean>('show', { default: false })
const location = defineModel<string | undefined>('location')

defineEmits<{ confirm: [] }>()
</script>
