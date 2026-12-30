<template>
  <EmailGateDialog v-model:show="open" gate="delivery_note" :record-code="orderCode" />
</template>

<script setup lang="ts">
import { warehouseApiRoutesGateEmailsGetEmailDraft } from '@/client'
import { useApi } from '@/composables/use-api'
import { watch } from 'vue'
import EmailGateDialog from './EmailGateDialog.vue'

// headless: only the dialog + the availability check, the trigger lives in the parent
const props = defineProps<{
  // the sales order the výdejka belongs to
  orderCode: string
  // the výdejka is complete - the moment the delivery note is due
  completed: boolean
  // quick sells mail the delivery note by themselves: no popup, button only
  quick?: boolean
}>()

const { onResponse } = useApi()
// the gate is offered - the parent shows its entry point (e.g. a menu item)
const available = defineModel<boolean>('available', { default: false })
const open = defineModel<boolean>('open', { default: false })

// the manual button is offered for every shipping type, the popup on completion
// only for personal pickups (`automatic`) - the server decides
const check = async (): Promise<{ offered: boolean; automatic: boolean }> => {
  const response = onResponse(
    await warehouseApiRoutesGateEmailsGetEmailDraft({
      path: { gate: 'delivery_note', record_code: props.orderCode },
    }),
    { hideNotification: true },
  )
  // not read back from the model: a controlled parent only updates it on the next tick
  const offered = !!response?.data?.applies && !!response.data.smtp_configured
  available.value = offered
  return { offered, automatic: offered && response?.data?.automatic !== false }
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
    if (!wasCompleted) {
      const { automatic } = await check()
      if (automatic && !props.quick) open.value = true
    }
  },
)
</script>
