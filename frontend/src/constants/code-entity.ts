import type { CodeEntityType, CodeMatchSchema } from '@/client'
import type { RouteLocationRaw } from 'vue-router'

interface CodeEntityConfig {
  label: string
  icon: string
  /** name of the detail route, its single param and where to go if there is no detail page */
  detail?: { routeName: string; param: string }
  listRouteName?: string
}

export const CODE_ENTITIES: Record<CodeEntityType, CodeEntityConfig> = {
  warehouse_item: {
    label: 'Skladová položka',
    icon: 'sym_o_package_2',
    detail: { routeName: 'warehouseItemDetail', param: 'itemId' },
  },
  batch: {
    label: 'Šarže',
    icon: 'sym_o_barcode',
    detail: { routeName: 'batchDetail', param: 'id' },
  },
  location: { label: 'Skladové místo', icon: 'sym_o_location_on', listRouteName: 'warehouses' },
  product: {
    label: 'Produkt',
    icon: 'sym_o_inventory_2',
    detail: { routeName: 'productDetail', param: 'productCode' },
  },
  customer: {
    label: 'Zákazník',
    icon: 'sym_o_contacts_product',
    detail: { routeName: 'customerDetail', param: 'customerCode' },
  },
  inbound_order: {
    label: 'Nákupní objednávka',
    icon: 'sym_o_receipt',
    detail: { routeName: 'inboundOrderDetail', param: 'code' },
  },
  outbound_order: {
    label: 'Prodejní objednávka',
    icon: 'sym_o_receipt_long',
    detail: { routeName: 'outboundOrderDetail', param: 'code' },
  },
  outbound_calculation: {
    label: 'Nabídka',
    icon: 'sym_o_calculate',
    detail: { routeName: 'outboundCalculationDetail', param: 'code' },
  },
  invoice: {
    label: 'Faktura',
    icon: 'sym_o_attach_money',
    detail: { routeName: 'invoiceDetail', param: 'code' },
  },
  credit_note_supplier: {
    label: 'Přijatý dobropis',
    icon: 'sym_o_undo',
    detail: { routeName: 'creditNoteReceivedDetail', param: 'code' },
  },
  credit_note_customer: {
    label: 'Vydaný dobropis',
    icon: 'sym_o_undo',
    detail: { routeName: 'creditNoteIssuedDetail', param: 'code' },
  },
  manufacturing_order: {
    label: 'Výrobní požadavek',
    icon: 'sym_o_manufacturing',
    detail: { routeName: 'manufacturingOrderDetail', param: 'code' },
  },
  warehouse_inbound_order: {
    label: 'Příjemka',
    icon: 'sym_o_input',
    detail: { routeName: 'warehouseInboundOrderDetail', param: 'code' },
  },
  warehouse_outbound_order: {
    label: 'Výdejka',
    icon: 'sym_o_output',
    detail: { routeName: 'warehouseOutboundOrderDetail', param: 'code' },
  },
}

/** The entity's own page - `null` if it has none (location). */
export function detailRoute(match: CodeMatchSchema): RouteLocationRaw | null {
  const { detail } = CODE_ENTITIES[match.entity_type]
  if (!detail || !match.identifier) return null
  return { name: detail.routeName, params: { [detail.param]: match.identifier } }
}

/** Best place to send the user to for the entity: its page, else the list it lives in. */
export function linkRoute(match: CodeMatchSchema): RouteLocationRaw | null {
  const listRouteName = CODE_ENTITIES[match.entity_type].listRouteName
  return detailRoute(match) ?? (listRouteName ? { name: listRouteName } : null)
}
