<template>
  <q-btn
    v-if="canConfirm"
    unelevated
    color="positive"
    icon="sym_o_order_approve"
    label="potvrdit"
    @click="confirmDialog = true"
    :disable="!order.items?.length || !!missingOwnCodes.length"
  >
    <q-tooltip v-if="missingOwnCodes.length">
      Zákazník vyžaduje vlastní kódy - chybí u {{ missingOwnCodes.length }} položek
    </q-tooltip>
  </q-btn>
  <q-btn
    v-if="editable"
    unelevated
    color="negative"
    label="Zrušit"
    icon="sym_o_close"
    @click="cancelDialog = true"
  />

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

  <ConfirmDialog
    v-model:show="cancelDialog"
    title="Uzavřít přijatou objednávku?"
    @confirm="transition('cancel')"
  >
    <span>objednávka bude označena jako <OutboundOrderStateBadge state="cancelled" />.</span>
  </ConfirmDialog>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesOutboundOrdersGetOutboundOrder,
  warehouseApiRoutesOutboundOrdersTransitionOutboundOrder,
  type OutboundOrderSchema,
} from '@/client'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import EmailGateDialog from '@/components/email/EmailGateDialog.vue'
import { useApi } from '@/composables/use-api'
import { itemsMissingOwnCode } from '@/utils/own-codes'
import { useQuasar } from 'quasar'
import { computed, ref } from 'vue'
import OutboundOrderStateBadge from './OutboundOrderStateBadge.vue'

defineProps<{ editable: boolean }>()

const order = defineModel<OutboundOrderSchema>('order', { required: true })
const { onResponse } = useApi()
const $q = useQuasar()

// a freshly created order has to be checked and confirmed by hand, only then
// the warehouse order is created
const canConfirm = computed(() => order.value.state === 'submitted')

const missingOwnCodes = computed(() => itemsMissingOwnCode(order.value))

const confirmDialog = ref(false)
const cancelDialog = ref(false)

// the confirmation (and the e-mail) is done by the dialog, only the order is refreshed
const reload = async () => {
  const data = onResponse(
    await warehouseApiRoutesOutboundOrdersGetOutboundOrder({
      path: { order_code: order.value.code },
    }),
  )
  if (data) order.value = data.data
}

const transition = async (action: 'next' | 'cancel') => {
  const response = await warehouseApiRoutesOutboundOrdersTransitionOutboundOrder({
    path: { order_code: order.value.code },
    body: { action },
  })
  const data = onResponse(response)
  if (data) {
    order.value = data.data
    if (data.data.print_warning) $q.notify({ type: 'warning', message: data.data.print_warning })
  }
}
</script>
