<template>
  <div v-if="customer" class="flex flex-col gap-2 flex-1">
    <CustomerProfileHeader :customer="customer" @edit="openEditor('identity')" />
    <CustomerQuickFacts :customer="customer" />
    <div class="flex flex-col lg:flex-row gap-2 items-start">
      <div class="flex flex-col gap-2 w-full lg:flex-1 min-w-0">
        <CustomerFlagsPanel v-model="customer" @edit="openEditor('flags')" />
        <CustomerWorkspaceTabs v-model:contacts="customerContacts" :customer="customer" />
      </div>
      <div class="flex flex-col gap-2 w-full lg:flex-1 min-w-0">
        <CustomerIdentityPanel :customer="customer" @edit="openEditor('identity')" />
        <CustomerTermsPanel :customer="customer" @edit="openEditor('terms')" />
      </div>
    </div>
  </div>
  <ForegroundPanel v-else class="grid justify-center w-full content-center text-center">
    <span class="text-5xl text-gray-5">404</span>
    <span class="text-lg text-gray-5"> ZÁKAZNÍK NENALEZEN </span>
  </ForegroundPanel>

  <CustomerUpsertDialog
    v-model:show="showCustomerUpsertDialog"
    v-model:tab="editorTab"
    v-model="editingCustomer"
    :customer-groups="customerGroups"
    title="Upravit zákazníka"
    submit-label="aktualizovat"
    :loading="savingCustomer"
    @submit="onSaveCustomer"
  />
</template>

<script setup lang="ts">
import type { CustomerCreateOrUpdateSchema, CustomerGroupSchema } from '@/client'
import {
  warehouseApiRoutesCustomerGetCustomer,
  warehouseApiRoutesCustomerGroupsGetCustomerGroups,
  warehouseApiRoutesCustomerUpdateCustomer,
} from '@/client'
import { mapContactToEditor, type ContactEditor } from '@/components/customer/contact-editor'
import CustomerFlagsPanel from '@/components/customer/CustomerFlagsPanel.vue'
import CustomerIdentityPanel from '@/components/customer/CustomerIdentityPanel.vue'
import CustomerProfileHeader from '@/components/customer/CustomerProfileHeader.vue'
import CustomerQuickFacts from '@/components/customer/CustomerQuickFacts.vue'
import CustomerQuickFacts from '@/components/customer/CustomerQuickFacts.vue'
import CustomerTermsPanel from '@/components/customer/CustomerTermsPanel.vue'
import CustomerUpsertDialog, {
  type CustomerDialogTab,
} from '@/components/customer/CustomerUpsertDialog.vue'
import CustomerWorkspaceTabs from '@/components/customer/CustomerWorkspaceTabs.vue'
import ForegroundPanel from '@/components/ForegroundPanel.vue'
import { useApi } from '@/composables/use-api'
import { useQuasar } from 'quasar'
import { ref } from 'vue'

const props = defineProps<{
  customerCode: string
}>()

const { onResponse } = useApi()
const $q = useQuasar()
const showCustomerUpsertDialog = ref(false)
const savingCustomer = ref(false)
const editorTab = ref<CustomerDialogTab>('identity')

const result = await warehouseApiRoutesCustomerGetCustomer({
  path: { customer_code: props.customerCode },
})
const customerGroupsResult = await warehouseApiRoutesCustomerGroupsGetCustomerGroups({
  query: { page: 1, page_size: 200 },
})
const customerGroups = ref<CustomerGroupSchema[]>(customerGroupsResult.data?.data ?? [])

const customer = ref(result.data?.data)
const customerContacts = ref<ContactEditor[]>(
  (customer.value?.contacts ?? []).map(mapContactToEditor),
)

const editingCustomer = ref<CustomerCreateOrUpdateSchema>({
  code: '',
  name: '',
  customer_type: '',
  price_type: '',
  customer_group_code: '',
  is_self: false,
  is_supplier: false,
  requires_origin_country: false,
})

const openEditor = (tab: CustomerDialogTab) => {
  const c = customer.value
  if (!c) return
  editingCustomer.value = {
    code: c.code,
    name: c.name,
    email: c.email,
    invoice_emails: c.invoice_emails,
    phone: c.phone,
    street: c.street,
    city: c.city,
    postal_code: c.postal_code,
    state: c.state,
    identification: c.identification,
    tax_identification: c.tax_identification,
    customer_type: c.customer_type,
    price_type: c.price_type,
    invoice_due_days: c.invoice_due_days,
    block_after_due_days: c.block_after_due_days,
    is_self: c.is_self,
    is_supplier: c.is_supplier,
    requires_origin_country: c.requires_origin_country,
    minimum_item_value_enabled: c.minimum_item_value_enabled,
    minimum_item_value: c.minimum_item_value,
    requires_own_codes: c.requires_own_codes,
    requires_order_email: c.requires_order_email,
    currency: c.currency,
    default_payment_method_name: c.default_payment_method?.name,
    data_collection_agreement: c.data_collection_agreement,
    marketing_data_use_agreement: c.marketing_data_use_agreement,
    is_valid: c.is_valid,
    is_deleted: c.is_deleted,
    customer_group_code: c.group.code,
    discount_group_code: c.discount_group?.code,
    owner: c.owner,
    responsible_user: c.responsible_user,
    note: c.note,
    register_information: c.register_information,
  }
  editorTab.value = tab
  showCustomerUpsertDialog.value = true
}

const onSaveCustomer = async (body: CustomerCreateOrUpdateSchema) => {
  if (!customer.value) return

  savingCustomer.value = true
  try {
    const result = await warehouseApiRoutesCustomerUpdateCustomer({
      path: { customer_code: customer.value.code },
      body,
    })

    const response = onResponse(result)
    if (!response?.data) return

    customer.value = response.data
    showCustomerUpsertDialog.value = false
    $q.notify({ type: 'positive', message: 'Zákazník byl aktualizován.' })
  } finally {
    savingCustomer.value = false
  }
}
</script>
