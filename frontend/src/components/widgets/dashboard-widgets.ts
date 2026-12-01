import type { Component } from 'vue'
import ActiveOrdersWidget from './ActiveOrdersWidget.vue'
import ActiveWarehouseOrdersWidget from './ActiveWarehouseOrdersWidget.vue'
import MonthlyProfitWidget from './MonthlyProfitWidget.vue'
import MonthlyTurnoverWidget from './MonthlyTurnoverWidget.vue'
import WarehouseValueWidget from './WarehouseValueWidget.vue'

export interface DashboardWidgetDefinition {
  key: string
  label: string
  description: string
  icon: string
  component: Component
}

/** Catalogue of widgets that can be placed into the "Klíčové ukazatele" dashboard grid. */
export const DASHBOARD_WIDGETS: DashboardWidgetDefinition[] = [
  {
    key: 'warehouseValue',
    label: 'Hodnota skladu',
    description: 'Aktuální hodnota skladu a její vývoj',
    icon: 'sym_o_warehouse',
    component: WarehouseValueWidget,
  },
  {
    key: 'activeOrders',
    label: 'Aktivní objednávky',
    description: 'Otevřené příchozí a odchozí objednávky',
    icon: 'sym_o_receipt_long',
    component: ActiveOrdersWidget,
  },
  {
    key: 'activeWarehouseOrders',
    label: 'Aktivní příjemky a výdejky',
    description: 'Rozpracované skladové doklady',
    icon: 'sym_o_swap_horiz',
    component: ActiveWarehouseOrdersWidget,
  },
  {
    key: 'monthlyTurnover',
    label: 'Měsíční obrat',
    description: 'Obrat od 1. dne měsíce, minulý měsíc a trend za 12 měsíců',
    icon: 'sym_o_payments',
    component: MonthlyTurnoverWidget,
  },
  {
    key: 'monthlyProfit',
    label: 'Měsíční zisk',
    description: 'Zisk od 1. dne měsíce, minulý měsíc a trend za 12 měsíců',
    icon: 'sym_o_trending_up',
    component: MonthlyProfitWidget,
  },
]

export const DASHBOARD_WIDGET_KEYS = DASHBOARD_WIDGETS.map((widget) => widget.key)
