<template>
  <div class="flex flex-col gap-2">
    <ForegroundPanel v-for="(contact, index) in contacts" :key="contact.id ?? index">
      <q-expansion-item
        icon="sym_o_contact_phone"
        :label="contactLabel(contact)"
        :caption="contact.email"
      >
        <div class="mt-2 flex gap-2">
          <CustomerContactPersonForm v-model="contacts[index]" readonly class="flex-1" />
          <div class="flex flex-col gap-2">
            <q-btn flat round icon="edit" size="md" @click="onEditContact(index)" />
            <q-btn
              flat
              round
              icon="delete"
              color="negative"
              size="md"
              @click="onDeleteContact(index)"
            />
          </div>
        </div>
      </q-expansion-item>
    </ForegroundPanel>
    <EmptyPanel class="py-5">
      <div class="flex flex-col justify-center items-center">
        <q-btn flat icon="add" label="Přidat nový kontakt" @click="onAddContact" />
      </div>
    </EmptyPanel>

    <ContactPersonUpsertDialog
      v-model:show="showDialog"
      v-model="editingContact"
      :title="`${isCreating ? 'Nový' : 'Upravit'} Kontakt`"
      :submit-label="isCreating ? 'vytvořit' : 'aktualizovat'"
      :loading="saving"
      @submit="onSaveContact"
    />
  </div>
</template>

<script setup lang="ts">
import type { ContactPersonCreateOrUpdateSchema } from '@/client'
import {
  warehouseApiRoutesCustomerCreateCustomerContact,
  warehouseApiRoutesCustomerDeleteCustomerContact,
  warehouseApiRoutesCustomerUpdateCustomerContact,
} from '@/client'
import { type ContactEditor, mapContactToEditor } from '@/components/customer/contact-editor'
import ContactPersonUpsertDialog from '@/components/customer/ContactPersonUpsertDialog.vue'
import CustomerContactPersonForm from '@/components/customer/CustomerContactPersonForm.vue'
import EmptyPanel from '@/components/EmptyPanel.vue'
import ForegroundPanel from '@/components/ForegroundPanel.vue'
import { useApi } from '@/composables/use-api'
import { useQuasar } from 'quasar'
import { ref } from 'vue'

const contacts = defineModel<ContactEditor[]>({ required: true })
const props = defineProps<{ customerCode: string }>()

const { onResponse } = useApi()
const $q = useQuasar()

const showDialog = ref(false)
const saving = ref(false)
const isCreating = ref(false)
const editingIndex = ref<number | null>(null)

const emptyContact = (): ContactEditor => ({
  title_pre: '',
  first_name: '',
  middle_name: '',
  last_name: '',
  title_post: '',
  email: '',
  phone: '',
  birth_date: '',
  street: '',
  city: '',
  postal_code: '',
  state: '',
  profile_picture_url: '',
  is_deleted: false,
  note: '',
})
const editingContact = ref<ContactEditor>(emptyContact())

const contactLabel = (c: ContactEditor) =>
  [c.title_pre, c.first_name, c.last_name, c.title_post].filter(Boolean).join(' ')

const toPayload = (body: ContactPersonCreateOrUpdateSchema) => ({
  ...body,
  birth_date: body.birth_date || undefined,
})

const onAddContact = () => {
  isCreating.value = true
  editingIndex.value = null
  editingContact.value = emptyContact()
  showDialog.value = true
}

const onEditContact = (index: number) => {
  isCreating.value = false
  editingIndex.value = index
  editingContact.value = { ...contacts.value[index]! }
  showDialog.value = true
}

const onDeleteContact = (index: number) => {
  const contact = contacts.value[index]!
  if (!contact.id) return

  $q.dialog({
    title: 'Smazat kontakt',
    message: `Opravdu chcete smazat kontakt ${contact.first_name} ${contact.last_name}?`,
    cancel: true,
    persistent: true,
  }).onOk(async () => {
    try {
      const result = await warehouseApiRoutesCustomerDeleteCustomerContact({
        path: { customer_code: props.customerCode, contact_id: contact.id! },
      })
      if (!onResponse(result)) return
      contacts.value.splice(index, 1)
      $q.notify({ type: 'positive', message: 'Kontakt byl smazán.' })
    } catch {
      $q.notify({ type: 'negative', message: 'Chyba při mazání kontaktu.' })
    }
  })
}

const onSaveContact = async (body: ContactPersonCreateOrUpdateSchema) => {
  saving.value = true
  try {
    if (isCreating.value) {
      const result = await warehouseApiRoutesCustomerCreateCustomerContact({
        path: { customer_code: props.customerCode },
        body: toPayload(body),
      })
      const response = onResponse(result)
      if (!response) return
      contacts.value.push(mapContactToEditor(response))
      $q.notify({ type: 'positive', message: 'Kontakt byl vytvořen.' })
    } else if (editingIndex.value !== null) {
      const contact = contacts.value[editingIndex.value]!
      const result = await warehouseApiRoutesCustomerUpdateCustomerContact({
        path: { customer_code: props.customerCode, contact_id: contact.id! },
        body: toPayload(body),
      })
      const response = onResponse(result)
      if (!response) return
      contacts.value[editingIndex.value] = mapContactToEditor(response)
      $q.notify({ type: 'positive', message: 'Kontakt byl aktualizován.' })
    }
    showDialog.value = false
  } finally {
    saving.value = false
  }
}
</script>
