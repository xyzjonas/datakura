<template>
  <q-btn
    v-if="available"
    unelevated
    outline
    color="primary"
    icon="sym_o_forward_to_inbox"
    label="Odeslat dodací list"
    data-test="delivery-note-send-email"
    @click="dialog = true"
  >
    <q-tooltip :offset="[0, 10]"
      >Zákazník si zboží vyzvedává osobně - pošlete mu dodací list</q-tooltip
    >
  </q-btn>
  <EmailGateDialog
    v-model:show="dialog"
    gate="delivery_note"
    :record-code="orderCode"
  />
</template>

<script setup lang="ts">
import { warehouseApiRoutesGateEmailsGetEmailDraft } from '@/client'
import { useApi } from '@/composables/use-api'
import { ref, watch } from 'vue'
import EmailGateDialog from './EmailGateDialog.vue'

const props = defineProps<{
  // the sales order the výdejka belongs to
  orderCode: string
  // the výdejka is complete - the moment the delivery note is due
  completed: boolean
}>()

const { onResponse } = useApi()
const available = ref(false)
const dialog = ref(false)

// the gate applies to personal pickups only, the server decides
const check = async (): Promise<boolean> => {
  const response = onResponse(
    await warehouseApiRoutesGateEmailsGetEmailDraft({
      path: { gate: 'delivery_note', record_code: props.orderCode },
    }),
    { hideNotification: true },
  )
  available.value = !!response?.data?.applies && !!response.data.smtp_configured
  return available.value
}

// already completed on arrival: only offer the button, no popup
if (props.completed) void check()

// completed while the page is open (the last item was just picked): ask right away
watch(
  () => props.completed,
  async (completed, wasCompleted) => {
    if (!completed) {
      available.value = false
      return
    }
    if (!wasCompleted && (await check())) dialog.value = true
  },
)
</script>
