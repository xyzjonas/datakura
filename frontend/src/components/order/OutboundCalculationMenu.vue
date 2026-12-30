<template>
  <DocumentActionsMenu>
    <DocumentMenuItem
      icon="sym_o_forward_to_inbox"
      label="Odeslat e-mailem"
      data-test="offer-send-email"
      :disable="!calculation.items?.length"
      @click="emailDialog = true"
    />
    <DocumentMenuItem
      icon="sym_o_content_copy"
      label="Duplikovat"
      data-test="duplicate"
      :disable="duplicating"
      @click="emit('duplicate')"
    />
    <OrderFileMenuItems kind="outbound_calculation" :code="calculation.code" />
    <DocumentMenuItem
      v-if="editable"
      icon="sym_o_lock"
      label="Uzavřít"
      data-test="close"
      @click="transition('close')"
    />
    <DocumentMenuItem
      v-else-if="!calculation.order_code"
      icon="sym_o_lock_open"
      label="Znovu otevřít"
      data-test="reopen"
      @click="transition('reopen')"
    />
    <template #danger>
      <DocumentMenuItem
        danger
        icon="sym_o_close"
        label="Zrušit"
        data-test="cancel"
        @click="deleteDialog = true"
      />
    </template>
  </DocumentActionsMenu>

  <EmailGateDialog v-model:show="emailDialog" gate="offer" :record-code="calculation.code" />

  <ConfirmDialog v-model:show="deleteDialog" title="Smazat kalkulaci?" @confirm="remove">
    <span>Kalkulace zmizí ze seznamů, ale v systému zůstane uložená.</span>
  </ConfirmDialog>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesOutboundCalculationsDeleteOutboundCalculation,
  warehouseApiRoutesOutboundCalculationsTransitionOutboundCalculation,
  type OutboundCalculationSchema,
} from '@/client'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import DocumentActionsMenu from '@/components/document/DocumentActionsMenu.vue'
import DocumentMenuItem from '@/components/document/DocumentMenuItem.vue'
import EmailGateDialog from '@/components/email/EmailGateDialog.vue'
import { useApi } from '@/composables/use-api'
import { useAppRouter } from '@/composables/use-app-router'
import { useQuasar } from 'quasar'
import { ref } from 'vue'
import OrderFileMenuItems from './OrderFileMenuItems.vue'

defineProps<{ editable: boolean; duplicating?: boolean }>()
const emit = defineEmits<{ (e: 'duplicate'): void }>()

const calculation = defineModel<OutboundCalculationSchema>('calculation', { required: true })
const { onResponse } = useApi()
const { goToCalculations } = useAppRouter()
const $q = useQuasar()

const deleteDialog = ref(false)
const emailDialog = ref(false)

const transition = async (action: 'close' | 'reopen') => {
  const response = await warehouseApiRoutesOutboundCalculationsTransitionOutboundCalculation({
    path: { calculation_code: calculation.value.code },
    body: { action },
  })
  const data = onResponse(response)
  if (data) {
    calculation.value = data.data
  }
}

const remove = async () => {
  const response = await warehouseApiRoutesOutboundCalculationsDeleteOutboundCalculation({
    path: { calculation_code: calculation.value.code },
  })
  if (onResponse(response)) {
    $q.notify({ type: 'positive', message: 'Kalkulace smazána' })
    goToCalculations()
  }
}
</script>
