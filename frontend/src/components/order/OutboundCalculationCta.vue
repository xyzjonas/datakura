<template>
  <q-btn
    unelevated
    color="positive"
    icon="sym_o_order_approve"
    label="vytvořit objednávku"
    data-test="cta-create-order"
    :disable="!calculation.items?.length || !!missingOwnCodes.length"
    @click="createOrderDialog = true"
  >
    <q-tooltip v-if="missingOwnCodes.length">
      Zákazník vyžaduje vlastní kódy - chybí u {{ missingOwnCodes.length }} položek
    </q-tooltip>
  </q-btn>

  <ConfirmDialog
    v-model:show="createOrderDialog"
    title="Vytvořit objednávku?"
    @confirm="createOrder"
  >
    <span>
      Z kalkulace bude vytvořena přijatá objednávka ve stavu
      <OutboundOrderStateBadge state="submitted" />. Kalkulace zůstane beze změny a bude uzavřena.
    </span>
  </ConfirmDialog>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesOutboundCalculationsCreateOrderFromOutboundCalculation,
  type OutboundCalculationSchema,
} from '@/client'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import { useApi } from '@/composables/use-api'
import { useAppRouter } from '@/composables/use-app-router'
import { itemsMissingOwnCode } from '@/utils/own-codes'
import { useQuasar } from 'quasar'
import { computed, ref } from 'vue'
import OutboundOrderStateBadge from './OutboundOrderStateBadge.vue'

const props = defineProps<{ calculation: OutboundCalculationSchema }>()

const { onResponse } = useApi()
const { goToOrderOut } = useAppRouter()
const $q = useQuasar()

const missingOwnCodes = computed(() => itemsMissingOwnCode(props.calculation))
const createOrderDialog = ref(false)

const createOrder = async () => {
  const response = await warehouseApiRoutesOutboundCalculationsCreateOrderFromOutboundCalculation({
    path: { calculation_code: props.calculation.code },
  })
  const data = onResponse(response)
  if (data) {
    $q.notify({ type: 'positive', message: `Objednávka vytvořena: ${data.data.code}` })
    goToOrderOut(data.data.code)
  }
}
</script>
