<template>
  <ForegroundPanel no-padding class="flex flex-col" data-test="workspace-tabs">
    <q-tabs
      v-model="tab"
      dense
      align="left"
      active-color="primary"
      class="border-b dark:border-dark-3"
    >
      <q-tab
        v-for="item in tabs"
        :key="item.name"
        :name="item.name"
        :label="item.label"
        :data-test="`tab-${item.name}`"
        no-caps
      />
    </q-tabs>
    <q-tab-panels v-model="tab" animated keep-alive class="bg-transparent">
      <q-tab-panel name="orders" class="p-3">
        <CustomerInboundOrdersWidget v-if="customer.is_supplier" :customer-code="customer.code" />
        <CustomerOutboundOrdersWidget v-else :customer-code="customer.code" />
      </q-tab-panel>
      <q-tab-panel v-if="!customer.is_supplier && isAdmin" name="quotes" class="p-3">
        <CustomerOutboundOrdersWidget :customer-code="customer.code" calculations />
      </q-tab-panel>
      <q-tab-panel name="contacts" class="p-3">
        <CustomerContactsTab v-model="contacts" :customer-code="customer.code" />
      </q-tab-panel>
    </q-tab-panels>
  </ForegroundPanel>
</template>

<script setup lang="ts">
import type { CustomerSchema } from '@/client'
import type { ContactEditor } from '@/components/customer/contact-editor'
import CustomerContactsTab from '@/components/customer/CustomerContactsTab.vue'
import CustomerInboundOrdersWidget from '@/components/customer/CustomerInboundOrdersWidget.vue'
import CustomerOutboundOrdersWidget from '@/components/customer/CustomerOutboundOrdersWidget.vue'
import ForegroundPanel from '@/components/ForegroundPanel.vue'
import { useAuth } from '@/composables/use-auth'
import { computed, watch } from 'vue'

const { isAdmin } = useAuth()
const props = defineProps<{ customer: CustomerSchema }>()
const contacts = defineModel<ContactEditor[]>('contacts', { required: true })
const tab = defineModel<string>('tab', { default: 'orders' })

// suppliers have inbound orders only, no quotes
const tabs = computed(() => [
  { name: 'orders', label: 'Historie objednávek' },
  ...(props.customer.is_supplier || !isAdmin.value ? [] : [{ name: 'quotes', label: 'Nabídky' }]),
  { name: 'contacts', label: `Kontaktní osoby (${contacts.value.length})` },
])

watch(
  () => props.customer.is_supplier,
  (isSupplier) => {
    if (isSupplier && tab.value === 'quotes') tab.value = 'orders'
  },
)
</script>
