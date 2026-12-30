<template>
  <OrderItemCard
    v-if="cardLayout"
    :item="item"
    :currency="currency"
    :readonly="readonly"
    :purchase-price="Number(item.unit_price ?? 0)"
    :requires-certification="item.requires_certification"
    :certification="item.certification"
    @edit="editDialog = true"
    @remove="removeDialog = true"
  >
    <template #requirements>
      <OriginCountryMarker class="mt-1 self-start" :country="item.origin_country" />
    </template>
  </OrderItemCard>
  <div v-else class="flex flex-col flex-1 gap-2">
    <div class="flex items-center w-full flex-nowrap">
      <div class="w-12">
        <IndexRectangle :index="item.index + 1" />
      </div>
      <!-- Product -->
      <div class="w-xs">
        <router-link
          :to="{ name: 'productDetail', params: { productCode: item.product.code } }"
          class="link font-medium leading-tight"
          >{{ item.product.name }}</router-link
        >
        <div class="text-xs text-gray-5">{{ item.product.code }}</div>
        <CertificationBadge
          class="mt-1"
          :requires-certification="item.requires_certification"
          :certification="item.certification"
        />
        <OriginCountryMarker class="mt-1" :country="item.origin_country" />
      </div>

      <div class="grid items-center grid-cols-4 flex-1 text-right">
        <!-- Amount -->
        <div class="flex flex-col">
          <span class="text-lg font-bold tabular-nums">{{ item.amount }}</span>
          <div class="text-xs text-gray-5">
            {{ item.amount }} x <q-badge color="gray">{{ item.product.unit }}</q-badge>
          </div>
        </div>

        <!-- Purchase price -->
        <div v-if="canSeeCosts" class="flex flex-col" data-test="item-purchase-price">
          <span class="tabular-nums font-semibold">{{ unitPrice }}</span>
          <span>{{ currency }}</span>
          <span class="text-xs text-muted">za {{ item.product.unit }}</span>
        </div>
        <div v-else />

        <!-- Total price -->
        <div v-if="canSeeCosts" class="flex flex-col" data-test="item-total-price">
          <span class="text-lg font-bold tabular-nums">{{ totalPrice }}</span>
          <span>{{ currency }}</span>
        </div>
        <div v-else />

        <!-- Actions -->
        <div class="flex gap-1 justify-end">
          <EditIconButton @click="editDialog = true" :disable="readonly">
            <q-tooltip>Upravit</q-tooltip>
          </EditIconButton>
          <CloseIconButton @click="removeDialog = true" :disable="readonly">
            <q-tooltip>Odebrat</q-tooltip>
          </CloseIconButton>
        </div>
      </div>
    </div>
  </div>

  <ConfirmDialog v-model:show="removeDialog" title="Odebrat položku" @confirm="$emit('remove')">
    Opravdu odebrat položku <strong>{{ item.product.name }}</strong
    >?
  </ConfirmDialog>

  <InboundOrderItemUpsertDialog
    ref="editDialogComponent"
    v-model:show="editDialog"
    :source="item"
    :currency="currency"
    @save="save"
  />
</template>

<script setup lang="ts">
import { useCostVisibility } from '@/composables/use-cost-visibility'
import {
  warehouseApiRoutesInboundOrdersUpdateItemInInboundOrder,
  type InboundOrderItemCreateSchema,
  type InboundOrderItemSchema,
} from '@/client'
import { useApi } from '@/composables/use-api'
import { useQuasar } from 'quasar'
import type { CertificationDraft } from '../certification/certification-upload'
import { useItemCertification } from '../certification/use-item-certification'
import { useOrderItemCardLayout } from '@/composables/use-order-item-card-layout'
import { computed, ref } from 'vue'
import OrderItemCard from './OrderItemCard.vue'
import OriginCountryMarker from '../OriginCountryMarker.vue'
import CertificationBadge from '../certification/CertificationBadge.vue'
import CloseIconButton from '../common/buttons/CloseIconButton.vue'
import EditIconButton from '../common/buttons/EditIconButton.vue'
import ConfirmDialog from '../ConfirmDialog.vue'
import IndexRectangle from '../IndexRectangle.vue'
import InboundOrderItemUpsertDialog from './InboundOrderItemUpsertDialog.vue'

const { canSeeCosts } = useCostVisibility()
const props = defineProps<{
  currency: string
  readonly?: boolean
  orderCode: string
}>()

defineEmits<{ (e: 'remove'): void }>()

const item = defineModel<InboundOrderItemSchema>('item', { required: true })

const cardLayout = useOrderItemCardLayout()
const editDialog = ref(false)
const editDialogComponent = ref<InstanceType<typeof InboundOrderItemUpsertDialog>>()

const $q = useQuasar()
const { onResponse } = useApi()
const attachCertification = useItemCertification()

const save = async (
  body: InboundOrderItemCreateSchema,
  _keepOpen: boolean,
  certification: CertificationDraft | null,
) => {
  const res = await warehouseApiRoutesInboundOrdersUpdateItemInInboundOrder({
    path: { order_code: props.orderCode, item_index: item.value.index },
    body,
  })
  const data = onResponse(res)
  if (!data?.data) {
    return
  }
  // the certificate can only be attached to an existing row
  item.value = await attachCertification(props.orderCode, data.data, certification)
  $q.notify({ type: 'positive', message: 'Položka aktualizována' })
  editDialogComponent.value?.reset(true)
}
const removeDialog = ref(false)

const unitPrice = computed(() => Number(item.value.unit_price).toFixed(2))
const totalPrice = computed(() => Number(item.value.total_price).toFixed(2))
</script>
