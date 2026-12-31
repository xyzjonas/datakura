import {
  warehouseApiRoutesStockAdjustmentsCreateStockAdjustment,
  warehouseApiRoutesStockAdjustmentsGetStockAdjustmentPermission,
  type StockAdjustmentSchema,
} from '@/client'
import { ref } from 'vue'

export const ADJUSTMENT_STATUS_LABELS: Record<string, string> = {
  pending: 'Čeká na schválení',
  confirmed: 'Potvrzeno',
  rejected: 'Zamítnuto',
}

export const ADJUSTMENT_STATUS_COLORS: Record<string, string> = {
  pending: 'warning',
  confirmed: 'positive',
  rejected: 'negative',
}

export type AdjustmentResult =
  | { ok: true; adjustment: StockAdjustmentSchema }
  | { ok: false; message: string }

/** Rounds away the float noise of `counted - current` (amounts have 4 decimal places) */
export const adjustmentDelta = (counted: number, current: number): number =>
  Math.round((counted - current) * 10000) / 10000

/** Files a stock adjustment: confirmed on the spot for permitted users, else pending */
export const submitStockAdjustment = async (
  itemId: number,
  delta: number,
  note = '',
): Promise<AdjustmentResult> => {
  const res = await warehouseApiRoutesStockAdjustmentsCreateStockAdjustment({
    body: { item_id: itemId, delta: String(delta), note },
  })
  const adjustment = res.data?.data
  if (res.response.ok && adjustment) return { ok: true, adjustment }
  const err = res.error as { error?: { exception?: string } } | undefined
  return { ok: false, message: err?.error?.exception ?? 'Korekci se nepodařilo uložit' }
}

/** Whether the current user may confirm (approve / reject) adjustments */
export const useCanConfirmAdjustments = () => {
  const canConfirm = ref(false)
  const load = async () => {
    const res = await warehouseApiRoutesStockAdjustmentsGetStockAdjustmentPermission()
    canConfirm.value = res.data?.data.can_confirm ?? false
  }
  return { canConfirm, load }
}
