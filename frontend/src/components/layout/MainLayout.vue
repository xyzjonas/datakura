<template>
  <q-layout view="lhh Lpr fff">
    <q-header v-if="!noLayout && !isLoading">
      <MobileHeader v-if="scannerMode" />
      <q-toolbar v-else class="flex gap-5 p-3 items-center">
        <CodeSearch class="w-[512px]" />
        <div class="ml-auto flex items-center gap-10">
          <IncognitoToggleButton />
          <LoginInfo />
        </div>
        <ToggleDrawerButton />
      </q-toolbar>
    </q-header>

    <q-drawer
      v-model="drawerOpened"
      v-if="!noLayout && !isLoading"
      side="left"
      :persistent="!scannerMode"
      :overlay="scannerMode"
      :width="scannerMode ? 280 : 300"
      class="text-white p-1 bg-dark-8"
    >
      <div class="flex flex-col h-full">
        <AppLogo class="mb-2 p-1" />
        <q-scroll-area class="flex-1 p-2">
          <q-list class="flex flex-col gap-1">
            <MenuList
              :items="[
                {
                  label: 'Domů',
                  icon: 'sym_o_space_dashboard',
                  routeName: 'home',
                },
              ]"
            />
            <q-item-label header class="text-gray-4">Produkty</q-item-label>
            <MenuList
              :items="[
                {
                  label: 'Produkty',
                  icon: 'sym_o_package_2',
                  routeName: 'products',
                  routeMatch: 'products,productDetail',
                },
                {
                  label: 'Skupiny',
                  icon: 'sym_o_flowchart',
                  routeName: 'productGroups',
                  routeMatch: 'productGroups,productGroupDetail',
                },
              ]"
            />
            <q-item-label v-if="!scannerMode" header class="text-gray-4"
              >Nákup / Prodej</q-item-label
            >
            <MenuList
              v-if="!scannerMode"
              :items="[
                ...(isAdmin
                  ? [
                      {
                        label: 'Nabídky',
                        icon: 'sym_o_calculate',
                        routeName: 'outboundCalculations',
                        routeMatch: 'outboundCalculations',
                      },
                    ]
                  : []),
                // {
                //   label: 'Poptávky',
                //   icon: 'sym_o_shopping_cart',
                //   routeName: '',
                //   routeMatch: '',
                //   disable: true,
                // },
                {
                  label: 'Objednávky',
                  icon: 'sym_o_receipt',
                  routeName: 'orders',
                  routeMatch: 'orders',
                },
                ...(isAdmin
                  ? [
                      {
                        label: 'Faktury',
                        icon: 'sym_o_attach_money',
                        routeName: 'invoices',
                        routeMatch: 'invoices,invoiceDetail',
                      },
                      {
                        label: 'Dobropisy',
                        icon: 'sym_o_undo',
                        routeName: 'creditNotes',
                        routeMatch: 'creditNotes,creditNoteDetail',
                      },
                    ]
                  : []),
              ]"
            />
            <q-item-label header class="text-gray-4">Sklad</q-item-label>
            <MenuList
              :items="[
                {
                  label: 'Skladová místa',
                  icon: 'sym_o_location_on',
                  routeName: 'warehouses',
                },
                {
                  label: 'Přesun zboží',
                  icon: 'sym_o_swap_horiz',
                  routeName: 'warehouseTransfer',
                },
                {
                  label: 'Korekce zásob',
                  icon: 'sym_o_fact_check',
                  routeName: 'stockAdjustments',
                },
                {
                  label: 'Pohyby',
                  icon: 'sym_o_swap_vert',
                  routeName: 'warehouseMovements',
                },
                {
                  label: 'Příjemky',
                  icon: 'sym_o_input',
                  routeName: 'warehouseInboundOrders',
                  routeMatch: 'warehouseInboundOrders,warehouseInboundOrderDetail',
                },
                {
                  label: 'Výdejky',
                  icon: 'sym_o_output',
                  routeName: 'warehouseOutboundOrders',
                  routeMatch: 'warehouseOutboundOrders,warehouseOutboundOrderDetail',
                },
                {
                  label: 'Stavy skladu',
                  icon: 'sym_o_history',
                  routeName: 'inventorySnapshots',
                  routeMatch: 'inventorySnapshots,inventorySnapshotDetail',
                },
                {
                  label: 'Šarže',
                  icon: 'sym_o_barcode',
                  routeName: 'batches',
                },
              ]"
            />
            <q-item-label v-if="!scannerMode" header class="text-gray-4">Výroba</q-item-label>
            <MenuList
              v-if="!scannerMode"
              :items="[
                {
                  label: 'Výrobní požadavky',
                  icon: 'sym_o_manufacturing',
                  routeName: 'manufacturingOrders',
                  routeMatch: 'manufacturingOrders,manufacturingOrderDetail',
                },
              ]"
            />
            <q-item-label v-if="!scannerMode" header class="text-gray-4">Zákazník</q-item-label>
            <MenuList
              v-if="!scannerMode"
              :items="[
                {
                  label: 'Zákazníci',
                  icon: 'sym_o_contacts_product',
                  routeName: 'customers',
                  routeMatch: 'customers,customerDetail',
                },
              ]"
            />
            <q-item-label header class="text-gray-4">Nastavení</q-item-label>
            <MenuList
              :items="[
                {
                  label: 'Nastavení Aplikace',
                  icon: 'sym_o_settings_applications',
                  routeName: 'settings',
                  routeMatch: 'settings',
                },
                ...(scannerMode
                  ? []
                  : [
                      {
                        label: 'Nápověda',
                        icon: 'sym_o_help',
                        routeName: 'help',
                        routeMatch: 'help',
                      },
                    ]),
              ]"
            />
          </q-list>
          <q-list class="flex flex-col gap-2"> </q-list>
        </q-scroll-area>

        <DrawerSelfCustomerCard />
      </div>
    </q-drawer>

    <BackToTopFab />

    <q-page-container>
      <q-page v-if="isLoading" class="grid justify-center content-center text-center">
        <q-spinner size="86px" :thickness="2" color="primary"></q-spinner>
        <span class="text-primary text-xl mt-5">Načítám</span>
      </q-page>
      <q-page
        v-else
        :padding="!scannerMode"
        :class="[
          'flex gap-2 flex-nowrap [&>*]:min-w-0',
          { 'p-2 max-w-full overflow-x-hidden': scannerMode },
        ]"
      >
        <slot></slot>
      </q-page>
    </q-page-container>
  </q-layout>
</template>

<script setup lang="ts">
import { useAuth } from '@/composables/use-auth'
import { useAppSettings } from '@/composables/use-app-settings'
import { useDrawer } from '@/composables/use-drawer'
import { useGlobalLoading } from '@/composables/use-global-loading'
import { computed, watch } from 'vue'
import { useRouter } from 'vue-router'
import AppLogo from '../AppLogo.vue'
import MenuList from '../MenuList.vue'
import CodeSearch from '../CodeSearch.vue'
import BackToTopFab from './BackToTopFab.vue'
import DrawerSelfCustomerCard from './DrawerSelfCustomerCard.vue'
import IncognitoToggleButton from './IncognitoToggleButton.vue'
import LoginInfo from './LoginInfo.vue'
import MobileHeader from './MobileHeader.vue'
import ToggleDrawerButton from './ToggleDrawerButton.vue'

const { isOpened, mobileOpened } = useDrawer()
const { scannerMode } = useAppSettings()
const { isAdmin } = useAuth()

// scanner layout: the drawer is an overlay that is not remembered between visits
const drawerOpened = computed({
  get: () => (scannerMode.value ? mobileOpened.value : isOpened.value),
  set: (value: boolean) => {
    if (scannerMode.value) mobileOpened.value = value
    else isOpened.value = value
  },
})

const { currentRoute } = useRouter()
watch(currentRoute, () => (mobileOpened.value = false))
const noLayout = computed(() => currentRoute.value.meta.disableLayout === true)

const { isLoading } = useGlobalLoading()
</script>

<style lang="scss" scoped>
// :deep(a) {
//   color: white !important;
// }
</style>
