import type { DashboardLayoutItemSchema } from '@/client'
import type { Component } from 'vue'
import ActiveOrdersWidget from './ActiveOrdersWidget.vue'
import ActiveWarehouseOrdersWidget from './ActiveWarehouseOrdersWidget.vue'
import HeroWidget from './HeroWidget.vue'
import OutboundOrdersListWidget from './OutboundOrdersListWidget.vue'
import MonthlyProfitWidget from './MonthlyProfitWidget.vue'
import MonthlyTurnoverWidget from './MonthlyTurnoverWidget.vue'
import RecentActivityWidget from './RecentActivityWidget.vue'
import RecentStockMovementsWidget from './RecentStockMovementsWidget.vue'
import WarehouseValueWidget from './WarehouseValueWidget.vue'

export interface DashboardWidgetDefinition {
  key: string
  label: string
  description: string
  icon: string
  component: Component
  /** initial size (grid units) when the widget is added from the picker */
  defaultSize: { w: number; h: number }
  /** a unique widget can be placed on the grid only once */
  unique: boolean
}

export type DashboardLayoutItem = DashboardLayoutItemSchema

export const DASHBOARD_COLUMNS = 12

/** Catalogue of widgets that can be placed into the home page dashboard grid. */
export const DASHBOARD_WIDGETS: DashboardWidgetDefinition[] = [
  {
    key: 'hero',
    label: 'Přehled skladu',
    description: 'Úvodní panel s rychlými odkazy na objednávky, produkty a přesun zásob',
    icon: 'sym_o_home',
    component: HeroWidget,
    defaultSize: { w: 12, h: 3 },
    unique: true,
  },
  {
    key: 'warehouseValue',
    label: 'Hodnota skladu',
    description: 'Aktuální hodnota skladu a její vývoj',
    icon: 'sym_o_warehouse',
    component: WarehouseValueWidget,
    defaultSize: { w: 4, h: 4 },
    unique: true,
  },
  {
    key: 'activeOrders',
    label: 'Aktivní objednávky',
    description: 'Otevřené příchozí a odchozí objednávky',
    icon: 'sym_o_receipt_long',
    component: ActiveOrdersWidget,
    defaultSize: { w: 4, h: 4 },
    unique: true,
  },
  {
    key: 'activeWarehouseOrders',
    label: 'Aktivní příjemky a výdejky',
    description: 'Rozpracované skladové doklady',
    icon: 'sym_o_swap_horiz',
    component: ActiveWarehouseOrdersWidget,
    defaultSize: { w: 4, h: 4 },
    unique: true,
  },
  {
    key: 'monthlyTurnover',
    label: 'Měsíční obrat',
    description: 'Obrat od 1. dne měsíce, minulý měsíc a trend za 12 měsíců',
    icon: 'sym_o_payments',
    component: MonthlyTurnoverWidget,
    defaultSize: { w: 6, h: 4 },
    unique: true,
  },
  {
    key: 'monthlyProfit',
    label: 'Měsíční zisk',
    description: 'Zisk od 1. dne měsíce, minulý měsíc a trend za 12 měsíců',
    icon: 'sym_o_trending_up',
    component: MonthlyProfitWidget,
    defaultSize: { w: 6, h: 4 },
    unique: true,
  },
  {
    key: 'recentActivity',
    label: 'Nedávná aktivita',
    description: 'Počet příchozích a odchozích objednávek za posledních 14 dní',
    icon: 'sym_o_monitoring',
    component: RecentActivityWidget,
    defaultSize: { w: 12, h: 5 },
    unique: true,
  },
  {
    key: 'recentStockMovements',
    label: 'Poslední skladové pohyby',
    description: 'Nejnovější příjmy, výdeje a přesuny zásob',
    icon: 'sym_o_swap_horiz',
    component: RecentStockMovementsWidget,
    defaultSize: { w: 12, h: 6 },
    unique: true,
  },
  {
    key: 'outboundOrdersList',
    label: 'Seznam odchozích objednávek',
    description: 'Nejnovější odchozí objednávky, nastavitelné sloupce a počet řádků',
    icon: 'sym_o_list_alt',
    component: OutboundOrdersListWidget,
    defaultSize: { w: 12, h: 6 },
    unique: true,
  },
]

export const DASHBOARD_WIDGET_KEYS = DASHBOARD_WIDGETS.map((widget) => widget.key)

export const getDashboardWidget = (key: string) =>
  DASHBOARD_WIDGETS.find((widget) => widget.key === key)

/** Layout of users who never customised the home page (equals the former static page). */
export const DEFAULT_DASHBOARD_LAYOUT: DashboardLayoutItem[] = [
  { key: 'hero', x: 0, y: 0, w: 12, h: 3 },
  { key: 'warehouseValue', x: 0, y: 3, w: 4, h: 4 },
  { key: 'activeOrders', x: 4, y: 3, w: 4, h: 4 },
  { key: 'activeWarehouseOrders', x: 8, y: 3, w: 4, h: 4 },
  { key: 'monthlyTurnover', x: 0, y: 7, w: 6, h: 4 },
  { key: 'monthlyProfit', x: 6, y: 7, w: 6, h: 4 },
  { key: 'recentActivity', x: 0, y: 11, w: 12, h: 5 },
  { key: 'recentStockMovements', x: 0, y: 16, w: 12, h: 6 },
]
