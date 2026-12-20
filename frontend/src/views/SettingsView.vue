<template>
  <div class="flex flex-1 gap-5">
    <div
      class="h-fit shrink-0 transition-all duration-200"
      :class="collapsed ? 'w-14' : 'w-72'"
      data-testid="settings-nav"
    >
      <div class="flex items-start gap-1" :class="collapsed ? 'justify-center' : 'justify-between'">
        <div v-if="!collapsed" class="min-w-0">
          <h1 class="text-lg">NASTAVENÍ</h1>
          <p class="flex gap-1 items-center text-muted text-xs">
            verze aplikace <strong>{{ APP_VERSION }}</strong>
            <q-btn
              flat
              dense
              icon="help"
              size="xs"
              @click="showWhatsNewDialog = !showWhatsNewDialog"
            >
              <q-tooltip :offset="[0, 10]">Zobrazit celý CHANGELOG</q-tooltip>
            </q-btn>
          </p>
        </div>
        <q-btn
          flat
          dense
          round
          size="sm"
          :icon="collapsed ? 'chevron_right' : 'chevron_left'"
          data-testid="settings-nav-toggle"
          @click="collapsed = !collapsed"
        >
          <q-tooltip :offset="[0, 10]">{{
            collapsed ? 'Rozbalit panel' : 'Sbalit panel'
          }}</q-tooltip>
        </q-btn>
      </div>
      <q-list class="flex flex-col gap-1 mt-2">
        <q-item
          v-for="item in items"
          :key="item.key"
          clickable
          v-ripple
          :active="item.key === selectedTab"
          active-class="bg-primary text-light"
          class="rounded-md"
          dense
          @click="selectedTab = item.key"
        >
          <q-item-section avatar>
            <q-icon :name="item.icon" :class="collapsed ? 'm-0' : 'mr-3'" />
          </q-item-section>
          <q-item-section v-if="!collapsed"> {{ item.label }} </q-item-section>
          <q-tooltip v-if="collapsed" anchor="center right" self="center left" :offset="[10, 0]">
            {{ item.label }}
          </q-tooltip>
        </q-item>
      </q-list>
    </div>
    <div class="flex-1 min-w-0">
      <Suspense>
        <component :is="selectedTabComponent" />
        <template #fallback>
          <div>...loading inner</div>
        </template>
      </Suspense>
    </div>
  </div>
  <ReleaseNotesDialog v-model:show="showWhatsNewDialog" show-all />
</template>

<script setup lang="ts">
import AccountSettingsTab from '@/components/settings/AccountSettingsTab.vue'
import UsersSettingsTab from '@/components/settings/UsersSettingsTab.vue'
import AppSettingsTab from '@/components/settings/AppSettingsTab.vue'
import DataImportSettingsTab from '@/components/settings/DataImportSettingsTab.vue'
import BackupsSettingsTab from '@/components/settings/BackupsSettingsTab.vue'
import DangerZoneSettingsTab from '@/components/settings/DangerZoneSettingsTab.vue'
import CustomerSettingsTab from '@/components/settings/CustomerSettingsTab.vue'
import DiscountSettingsTab from '@/components/settings/DiscountSettingsTab.vue'
import PackagingSettingsTab from '@/components/settings/PackagingSettingsTab.vue'
import PaymentSettingsTab from '@/components/settings/PaymentSettingsTab.vue'
import ShippingSettingsTab from '@/components/settings/ShippingSettingsTab.vue'
import PrintersSettingsTab from '@/components/settings/PrintersSettingsTab.vue'
import SnapshotSchedulesSettingsTab from '@/components/settings/SnapshotSchedulesSettingsTab.vue'
import CurrencySettingsTab from '@/components/settings/CurrencySettingsTab.vue'
import ProductSettingsTab from '@/components/settings/ProductSettingsTab.vue'
import DocumentTemplatesSettingsTab from '@/components/settings/DocumentTemplatesSettingsTab.vue'
import LabelTemplatesSettingsTab from '@/components/settings/LabelTemplatesSettingsTab.vue'
import EmailSettingsTab from '@/components/settings/EmailSettingsTab.vue'
import EmailTemplatesSettingsTab from '@/components/settings/EmailTemplatesSettingsTab.vue'
import { useLocalStorage } from '@vueuse/core'
import { computed, ref, shallowRef, watch, type Component } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuth } from '@/composables/use-auth'
import { APP_VERSION } from '@/utils/version'
import ReleaseNotesDialog from '@/components/ReleaseNotesDialog.vue'

const route = useRoute()
const router = useRouter()
const { user } = useAuth()
const isSuperuser = computed(() => user.value.is_superuser === true)
const selectedTabComponent = shallowRef<Component>()

const validTabs = new Set([
  'app',
  'currency',
  'location',
  'packaging',
  'products',
  'customers',
  'discounts',
  'payments',
  'shipping',
  'printers',
  'snapshots',
  'documents',
  'labels',
  'email',
  'email-templates',
  'import',
  'backups',
  'danger',
  'users',
  'account',
])

const superuserTabs = new Set([
  'users',
  'documents',
  'labels',
  'email',
  'email-templates',
  'danger',
])

const selectedTab = computed<string>({
  get() {
    const raw = route.query.tab
    if (
      typeof raw === 'string' &&
      validTabs.has(raw) &&
      (isSuperuser.value || !superuserTabs.has(raw))
    ) {
      return raw
    }
    return 'app'
  },
  set(value: string) {
    const query = { ...route.query, tab: value }
    router.push({ query })
  },
})

watch(
  selectedTab,
  (value: string) => {
    if (route.query.tab !== value) {
      router.replace({ query: { ...route.query, tab: value } })
    }

    if (value === 'app') {
      selectedTabComponent.value = AppSettingsTab
    } else if (value === 'currency') {
      selectedTabComponent.value = CurrencySettingsTab
    } else if (value === 'packaging') {
      selectedTabComponent.value = PackagingSettingsTab
    } else if (value === 'products') {
      selectedTabComponent.value = ProductSettingsTab
    } else if (value === 'customers') {
      selectedTabComponent.value = CustomerSettingsTab
    } else if (value === 'discounts') {
      selectedTabComponent.value = DiscountSettingsTab
    } else if (value === 'payments') {
      selectedTabComponent.value = PaymentSettingsTab
    } else if (value === 'shipping') {
      selectedTabComponent.value = ShippingSettingsTab
    } else if (value === 'printers') {
      selectedTabComponent.value = PrintersSettingsTab
    } else if (value === 'snapshots') {
      selectedTabComponent.value = SnapshotSchedulesSettingsTab
    } else if (value === 'documents') {
      selectedTabComponent.value = DocumentTemplatesSettingsTab
    } else if (value === 'labels') {
      selectedTabComponent.value = LabelTemplatesSettingsTab
    } else if (value === 'email') {
      selectedTabComponent.value = EmailSettingsTab
    } else if (value === 'email-templates') {
      selectedTabComponent.value = EmailTemplatesSettingsTab
    } else if (value === 'import') {
      selectedTabComponent.value = DataImportSettingsTab
    } else if (value === 'backups') {
      selectedTabComponent.value = BackupsSettingsTab
    } else if (value === 'danger') {
      selectedTabComponent.value = DangerZoneSettingsTab
    } else if (value === 'users') {
      selectedTabComponent.value = UsersSettingsTab
    } else if (value === 'account') {
      selectedTabComponent.value = AccountSettingsTab
    }
  },
  { immediate: true },
)

const allItems = [
  {
    key: 'app',
    label: 'Přizpůsobení',
    icon: 'sym_o_settings',
  },
  {
    key: 'currency',
    label: 'Měnové možnosti',
    icon: 'sym_o_currency_exchange',
  },
  // {
  //   key: 'location',
  //   label: 'Lokace a skladová místa',
  //   icon: 'sym_o_home_work',
  // },
  {
    key: 'packaging',
    label: 'Jednotky, balení a šarže',
    icon: 'sym_o_package_2',
  },
  {
    key: 'products',
    label: 'Typy zboží',
    icon: 'sym_o_shopping_cart',
  },
  {
    key: 'customers',
    label: 'Zákaznické skupiny',
    icon: 'sym_o_groups',
  },
  {
    key: 'discounts',
    label: 'Slevové skupiny',
    icon: 'sym_o_percent',
  },
  {
    key: 'payments',
    label: 'Platební metody',
    icon: 'sym_o_payments',
  },
  {
    key: 'shipping',
    label: 'Doprava',
    icon: 'sym_o_local_shipping',
  },
  {
    key: 'printers',
    label: 'Tiskárny',
    icon: 'sym_o_print',
  },
  {
    key: 'snapshots',
    label: 'Stav skladu',
    icon: 'sym_o_inventory_2',
  },
  {
    key: 'documents',
    label: 'Šablony dokumentů',
    icon: 'sym_o_description',
  },
  {
    key: 'labels',
    label: 'Šablony štítků',
    icon: 'sym_o_label',
  },
  {
    key: 'email',
    label: 'E-mail',
    icon: 'sym_o_mail',
  },
  {
    key: 'email-templates',
    label: 'E-mailové šablony',
    icon: 'sym_o_forward_to_inbox',
  },
  {
    key: 'users',
    label: 'Uživatelé',
    icon: 'sym_o_manage_accounts',
  },
  {
    key: 'account',
    label: 'Můj účet',
    icon: 'sym_o_account_circle',
  },
  {
    key: 'import',
    label: 'Import dat',
    icon: 'sym_o_upload_file',
  },
  {
    key: 'backups',
    label: 'Zálohy',
    icon: 'sym_o_backup',
  },
  {
    key: 'danger',
    label: 'Nebezpečná zóna',
    icon: 'sym_o_warning',
  },
]

const items = computed(() =>
  allItems.filter((item) => isSuperuser.value || !superuserTabs.has(item.key)),
)

const showWhatsNewDialog = ref(false)
const collapsed = useLocalStorage('settings-nav-collapsed', false)
</script>

<style lang="scss" scoped>
:deep(.q-item__section--avatar) {
  min-width: 0 !important;
  padding-right: 0;
}
</style>
