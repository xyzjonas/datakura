import type { CreditNoteDirection } from '@/client'
import { useRouter } from 'vue-router'

export const useAppRouter = () => {
  const router = useRouter()
  const goToCustomer = (code: string) => {
    router.push({ name: 'customerDetail', params: { customerCode: code } })
  }

  const goToWarehouseOrderIn = (code: string) => {
    router.push({ name: 'warehouseInboundOrderDetail', params: { code } })
  }

  const goToWarehouseOrderOut = (code: string) => {
    router.push({ name: 'warehouseOutboundOrderDetail', params: { code } })
  }

  const goToOrderIn = (code: string) => {
    router.push({ name: 'inboundOrderDetail', params: { code } })
  }

  const goToOrderOut = (code: string) => {
    router.push({ name: 'outboundOrderDetail', params: { code } })
  }

  const goToCalculation = (code: string) => {
    router.push({ name: 'outboundCalculationDetail', params: { code } })
  }

  const goToCalculations = () => {
    router.push({ name: 'outboundCalculations' })
  }

  const replaceOrderOut = (code: string) => {
    router.replace({ name: 'outboundOrderDetail', params: { code } })
  }

  const goToProduct = (code: string) => {
    router.push({ name: 'productDetail', params: { productCode: code } })
  }

  const goToCreditNote = (direction: CreditNoteDirection, code: string) => {
    router.push({
      name: direction === 'issued' ? 'creditNoteIssuedDetail' : 'creditNoteReceivedDetail',
      params: { code },
    })
  }

  const goToInvoice = (code: string) => {
    router.push({ name: 'invoiceDetail', params: { code } })
  }

  const goToManufacturingOrder = (code: string) => {
    router.push({ name: 'manufacturingOrderDetail', params: { code } })
  }

  return {
    goToCustomer,
    goToInvoice,
    goToOrderIn,
    goToOrderOut,
    goToCalculation,
    goToCalculations,
    replaceOrderOut,
    goToWarehouseOrderIn,
    goToWarehouseOrderOut,
    goToProduct,
    goToCreditNote,
    goToManufacturingOrder,
  }
}
