import {
  warehouseApiRoutesWarehouseOffloadOutboundItemsToChildOrder,
  warehouseApiRoutesWarehouseReoptimizeOutboundWarehouseOrder,
  type OutboundWarehouseOrderSchema,
} from '@/client'
import { useApi } from '@/composables/use-api'
import { unavailableRows } from '@/utils/picking-itinerary'
import { computed, ref, type Ref } from 'vue'

/** Picking itinerary actions of a výdejka shared by desktop and handheld UI. */
export const usePickingItinerary = (order: Ref<OutboundWarehouseOrderSchema>) => {
  const { onResponse } = useApi()

  const editable = computed(() => ['pending', 'started'].includes(order.value.state))
  const unavailable = computed(() => unavailableRows(order.value.order_items))

  const reoptimizing = ref(false)
  const reoptimize = async () => {
    reoptimizing.value = true
    try {
      const response = await warehouseApiRoutesWarehouseReoptimizeOutboundWarehouseOrder({
        path: { code: order.value.code },
      })
      const data = onResponse(response)
      if (data?.data) order.value = data.data
    } finally {
      reoptimizing.value = false
    }
  }

  /** Move every unavailable row (whole amount) to an open child výdejka. */
  const offloading = ref(false)
  const offloadUnavailable = async () => {
    if (unavailable.value.length === 0) return
    offloading.value = true
    try {
      const response = await warehouseApiRoutesWarehouseOffloadOutboundItemsToChildOrder({
        path: { code: order.value.code },
        body: {
          items: unavailable.value.map((row) => ({
            item_id: row.id,
            amount: Number(row.amount),
          })),
        },
      })
      const data = onResponse(response)
      if (data?.data) order.value = data.data
    } finally {
      offloading.value = false
    }
  }

  return { editable, unavailable, reoptimizing, reoptimize, offloading, offloadUnavailable }
}
