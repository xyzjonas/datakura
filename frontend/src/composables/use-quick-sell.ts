import {
  warehouseApiRoutesOutboundOrdersCloseQuickOrder,
  warehouseApiRoutesOutboundOrdersCreateQuickOrder,
  warehouseApiRoutesWarehouseAddAndPickQuickSellItem,
  type OutboundWarehouseOrderSchema,
} from '@/client'
import { containsCustomError } from '@/components/type-guards/api-error-response'
import { ref } from 'vue'
import { useRouter } from 'vue-router'

const QUICK_SELL_ERROR_CODE = 'WAR_0012'
const FALLBACK_MESSAGE = 'Operaci rychlého prodeje se nepodařilo dokončit.'

/** Czech inline message of a failed quick sell call (the backend sends it Czech already) */
export const quickSellErrorMessage = (response: { error?: unknown }): string => {
  if (containsCustomError(response.error)) {
    const { error_code: code, exception } = response.error.error
    if (code === QUICK_SELL_ERROR_CODE && exception) return String(exception)
  }
  return FALLBACK_MESSAGE
}

/** Quick sell (rychlý prodej) actions; failures land in `error` to be shown inline. */
export function useQuickSell() {
  const router = useRouter()
  const loading = ref(false)
  const error = ref<string | null>(null)

  const run = async <T>(call: () => Promise<{ data?: T; error?: unknown }>) => {
    loading.value = true
    error.value = null
    try {
      const response = await call()
      if (response.data === undefined) {
        error.value = quickSellErrorMessage(response)
        return undefined
      }
      return response.data
    } catch {
      error.value = FALLBACK_MESSAGE
      return undefined
    } finally {
      loading.value = false
    }
  }

  /** Create the quick sale for the customer and jump to its výdejka. */
  const start = async (customerCode: string): Promise<boolean> => {
    const result = await run(() =>
      warehouseApiRoutesOutboundOrdersCreateQuickOrder({ body: { customer_code: customerCode } }),
    )
    if (!result) return false
    await router.push({
      name: 'warehouseOutboundOrderDetail',
      params: { code: result.data.warehouse_order_code },
    })
    return true
  }

  /** Close the quick sale by its order code; true when it succeeded. */
  const close = async (orderCode: string): Promise<boolean> =>
    !!(await run(() =>
      warehouseApiRoutesOutboundOrdersCloseQuickOrder({ path: { order_code: orderCode } }),
    ))

  /** Add the warehouse item to the order and pick it; the updated výdejka or undefined. */
  const addAndPick = async (
    warehouseOrderCode: string,
    warehouseItemId: number,
    amount: number,
  ): Promise<OutboundWarehouseOrderSchema | undefined> =>
    (
      await run(() =>
        warehouseApiRoutesWarehouseAddAndPickQuickSellItem({
          path: { code: warehouseOrderCode },
          body: { warehouse_item_id: warehouseItemId, amount },
        }),
      )
    )?.data

  return { loading, error, start, close, addAndPick }
}
