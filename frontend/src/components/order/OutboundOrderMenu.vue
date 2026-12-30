<template>
  <DocumentActionsMenu>
    <DocumentMenuItem
      icon="sym_o_content_copy"
      label="Duplikovat"
      data-test="duplicate"
      :disable="duplicating"
      @click="emit('duplicate')"
    />
    <OrderFileMenuItems kind="outbound_order" :code="order.code" />
    <template v-if="editable" #danger>
      <DocumentMenuItem
        danger
        icon="sym_o_close"
        label="Zrušit"
        data-test="cancel"
        @click="cancelDialog = true"
      />
    </template>
  </DocumentActionsMenu>

  <ConfirmDialog v-model:show="cancelDialog" title="Uzavřít přijatou objednávku?" @confirm="cancel">
    <span>objednávka bude označena jako <OutboundOrderStateBadge state="cancelled" />.</span>
  </ConfirmDialog>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesOutboundOrdersTransitionOutboundOrder,
  type OutboundOrderSchema,
} from '@/client'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import DocumentActionsMenu from '@/components/document/DocumentActionsMenu.vue'
import DocumentMenuItem from '@/components/document/DocumentMenuItem.vue'
import { useApi } from '@/composables/use-api'
import { useQuasar } from 'quasar'
import { ref } from 'vue'
import OrderFileMenuItems from './OrderFileMenuItems.vue'
import OutboundOrderStateBadge from './OutboundOrderStateBadge.vue'

defineProps<{ editable: boolean; duplicating?: boolean }>()
const emit = defineEmits<{ (e: 'duplicate'): void }>()

const order = defineModel<OutboundOrderSchema>('order', { required: true })
const { onResponse } = useApi()
const $q = useQuasar()

const cancelDialog = ref(false)

const cancel = async () => {
  const response = await warehouseApiRoutesOutboundOrdersTransitionOutboundOrder({
    path: { order_code: order.value.code },
    body: { action: 'cancel' },
  })
  const data = onResponse(response)
  if (data) {
    order.value = data.data
    if (data.data.print_warning) $q.notify({ type: 'warning', message: data.data.print_warning })
  }
}
</script>
