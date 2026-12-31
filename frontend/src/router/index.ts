import { useAuth } from '@/composables/use-auth'
import { useGlobalLoading } from '@/composables/use-global-loading'
import ManufacturingOrdersView from '@/views/ManufacturingOrdersView.vue'
import ManufacturingOrderView from '@/views/ManufacturingOrderView.vue'
import BatchView from '@/views/BatchView.vue'
import BatchesView from '@/views/BatchesView.vue'
import CertificationView from '@/views/CertificationView.vue'
import CreditNotesView from '@/views/CreditNotesView.vue'
import CreditNoteView from '@/views/CreditNoteView.vue'
import CustomersView from '@/views/CustomersView.vue'
import CustomerView from '@/views/CustomerView.vue'
import GroupsView from '@/views/GroupsView.vue'
import HelpView from '@/views/HelpView.vue'
import HomeView from '@/views/HomeView.vue'
import InboundOrderView from '@/views/InboundOrderView.vue'
import InventorySnapshotView from '@/views/InventorySnapshotView.vue'
import InventorySnapshotsView from '@/views/InventorySnapshotsView.vue'
import InvoicesView from '@/views/InvoicesView.vue'
import InvoiceView from '@/views/InvoiceView.vue'
import OutboundCalculationsView from '@/views/OutboundCalculationsView.vue'
import OutboundCalculationView from '@/views/OutboundCalculationView.vue'
import OutboundOrderView from '@/views/OutboundOrderView.vue'
import LoginView from '@/views/LoginView.vue'
import OrdersView from '@/views/OrdersView.vue'
import QuickSellView from '@/views/QuickSellView.vue'
import ProductsView from '@/views/ProductsView.vue'
import ProductView from '@/views/ProductView.vue'
import SettingsView from '@/views/SettingsView.vue'
import WarehouseInboundOrdersView from '@/views/WarehouseInboundOrdersView.vue'
import WarehouseInboundOrderView from '@/views/WarehouseInboundOrderView.vue'
import WarehouseOutboundOrdersView from '@/views/WarehouseOutboundOrdersView.vue'
import WarehouseOutboundOrderView from '@/views/WarehouseOutboundOrderView.vue'
import WarehouseItemView from '@/views/WarehouseItemView.vue'
import WarehouseMovementsView from '@/views/WarehouseMovementsView.vue'
import StockAdjustView from '@/views/StockAdjustView.vue'
import StockAdjustmentsView from '@/views/StockAdjustmentsView.vue'
import WarehouseTransferView from '@/views/WarehouseTransferView.vue'
import WarehouseView from '@/views/WarehouseView.vue'
import { createRouter, createWebHashHistory, createWebHistory } from 'vue-router'
import { isNativePlatform } from '@/utils/api-base-url'
import { useDrawer } from '@/composables/use-drawer'
import { useQuasar } from 'quasar'

const router = createRouter({
  // the APK serves static files only - no server-side fallback for history mode
  history: isNativePlatform() ? createWebHashHistory() : createWebHistory(import.meta.env.BASE_URL),
  routes: [
    {
      path: '/',
      name: 'home',
      component: HomeView,
    },
    {
      path: '/help',
      name: 'help',
      component: HelpView,
    },
    {
      path: '/warehouse/inbound-orders/:code',
      name: 'warehouseInboundOrderDetail',
      component: WarehouseInboundOrderView,
      props: true,
    },
    {
      path: '/warehouse/inbound-orders',
      name: 'warehouseInboundOrders',
      component: WarehouseInboundOrdersView,
    },
    {
      path: '/warehouse/outbound-orders',
      name: 'warehouseOutboundOrders',
      component: WarehouseOutboundOrdersView,
    },
    {
      path: '/warehouse/outbound-orders/:code',
      name: 'warehouseOutboundOrderDetail',
      component: WarehouseOutboundOrderView,
      props: true,
    },
    {
      path: '/quick-sell',
      name: 'quickSell',
      component: QuickSellView,
    },
    {
      path: '/warehouse/movements',
      name: 'warehouseMovements',
      component: WarehouseMovementsView,
    },
    {
      path: '/warehouse/adjustments',
      name: 'stockAdjustments',
      component: StockAdjustmentsView,
    },
    {
      path: '/warehouse/adjust',
      name: 'stockAdjust',
      component: StockAdjustView,
    },
    {
      path: '/warehouse/transfer',
      name: 'warehouseTransfer',
      component: WarehouseTransferView,
    },
    {
      path: '/warehouses',
      name: 'warehouses',
      component: WarehouseView,
    },
    {
      path: '/warehouse/snapshots',
      name: 'inventorySnapshots',
      component: InventorySnapshotsView,
    },
    {
      path: '/warehouse/snapshots/:snapshotId',
      name: 'inventorySnapshotDetail',
      component: InventorySnapshotView,
      props: true,
    },
    {
      path: '/warehouse/warehouse-items/:itemId',
      name: 'warehouseItemDetail',
      component: WarehouseItemView,
      props: true,
    },
    {
      path: '/batches',
      name: 'batches',
      component: BatchesView,
    },
    {
      path: '/batches/:id',
      name: 'batchDetail',
      component: BatchView,
      props: true,
    },
    {
      path: '/certifications/:id',
      name: 'certificationDetail',
      component: CertificationView,
      props: true,
    },
    {
      path: '/products/:productCode',
      name: 'productDetail',
      component: ProductView,
      props: true,
    },
    {
      path: '/products',
      name: 'products',
      component: ProductsView,
    },
    {
      path: '/groups',
      name: 'productGroups',
      component: GroupsView,
    },
    {
      path: '/customers',
      name: 'customers',
      component: CustomersView,
    },
    {
      path: '/customers/:customerCode',
      name: 'customerDetail',
      component: CustomerView,
      props: true,
    },
    {
      path: '/orders',
      name: 'orders',
      component: OrdersView,
    },
    {
      path: '/credit-notes',
      name: 'creditNotes',
      meta: { adminOnly: true },
      component: CreditNotesView,
    },
    {
      path: '/credit-notes/issued/:code',
      name: 'creditNoteIssuedDetail',
      meta: { adminOnly: true },
      component: CreditNoteView,
      props: (route) => ({ code: route.params.code, direction: 'issued' }),
    },
    {
      path: '/credit-notes/received/:code',
      name: 'creditNoteReceivedDetail',
      meta: { adminOnly: true },
      component: CreditNoteView,
      props: (route) => ({ code: route.params.code, direction: 'received' }),
    },
    {
      path: '/inbound-orders/:code',
      name: 'inboundOrderDetail',
      component: InboundOrderView,
      props: true,
    },
    {
      path: '/outbound-calculations',
      name: 'outboundCalculations',
      meta: { adminOnly: true },
      component: OutboundCalculationsView,
    },
    {
      path: '/outbound-calculations/:code',
      name: 'outboundCalculationDetail',
      meta: { adminOnly: true },
      component: OutboundCalculationView,
      props: true,
    },
    {
      path: '/outbound-orders/:code',
      name: 'outboundOrderDetail',
      component: OutboundOrderView,
      props: true,
    },
    {
      path: '/invoices',
      name: 'invoices',
      meta: { adminOnly: true },
      component: InvoicesView,
    },
    {
      path: '/invoices/:code',
      name: 'invoiceDetail',
      meta: { adminOnly: true },
      component: InvoiceView,
      props: true,
    },
    {
      path: '/settings',
      name: 'settings',
      component: SettingsView,
    },
    {
      path: '/manufacturing-orders',
      name: 'manufacturingOrders',
      component: ManufacturingOrdersView,
    },
    {
      path: '/manufacturing-orders/:code',
      name: 'manufacturingOrderDetail',
      component: ManufacturingOrderView,
      props: true,
    },
    {
      path: '/login',
      name: 'login',
      component: LoginView,
      meta: {
        disableLayout: true,
      },
    },
  ],
})

router.beforeEach(async (to, from, next) => {
  if (to.name === 'login') {
    next()
    return
  }

  const { isLoading } = useGlobalLoading()
  const { whoami, loginVerified, isAdmin } = useAuth()
  // offers, invoices and credit notes are admin-only: send everybody else home
  const allow = () => (to.meta.adminOnly && !isAdmin.value ? next({ name: 'home' }) : next())

  if (loginVerified.value) {
    allow()
    return
  }

  try {
    isLoading.value = true
    const user = await whoami()
    if (user) {
      allow()
    } else {
      next({ name: 'login' })
    }
  } catch {
    next({ name: 'login' })
  } finally {
    isLoading.value = false
  }
})

router.afterEach(() => {
  const { close } = useDrawer()
  const $q = useQuasar()
  if ($q.screen.lt.md) {
    close()
  }
})

export default router
