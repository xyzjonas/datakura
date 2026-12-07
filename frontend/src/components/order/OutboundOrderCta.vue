<template>
  <q-btn
    unelevated
    color="positive"
    icon="sym_o_order_approve"
    label="potvrdit"
    data-test="cta-confirm"
    :disable="!order.items?.length || !!missingOwnCodes.length"
    @click="confirmDialog = true"
  >
    <q-tooltip v-if="missingOwnCodes.length">
      Zákazník vyžaduje vlastní kódy - chybí u {{ missingOwnCodes.length }} položek
    </q-tooltip>
  </q-btn>

  <EmailGateDialog
    v-model:show="confirmDialog"
    gate="outbound_order"
    :record-code="order.code"
    confirm-label="potvrdit"
    @done="reload"
  >
    <span>
      Objednávka přejde do stavu <OutboundOrderStateBadge state="picking" /> a bude vytvořena
      výdejka.
    </span>
  </EmailGateDialog>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesOutboundOrdersGetOutboundOrder,
  type OutboundOrderSchema,
} from '@/client'
import EmailGateDialog from '@/components/email/EmailGateDialog.vue'
import { useApi } from '@/composables/use-api'
import { itemsMissingOwnCode } from '@/utils/own-codes'
import { computed, ref } from 'vue'
import OutboundOrderStateBadge from './OutboundOrderStateBadge.vue'

const order = defineModel<OutboundOrderSchema>('order', { required: true })
const { onResponse } = useApi()

const missingOwnCodes = computed(() => itemsMissingOwnCode(order.value))
const confirmDialog = ref(false)

// the confirmation (and the e-mail) is done by the dialog, only the order is refreshed
const reload = async () => {
  const data = onResponse(
    await warehouseApiRoutesOutboundOrdersGetOutboundOrder({
      path: { order_code: order.value.code },
    }),
  )
  if (data) order.value = data.data
}
</script>
