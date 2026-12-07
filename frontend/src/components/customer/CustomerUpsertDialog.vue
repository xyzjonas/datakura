<template>
  <q-dialog v-model="showDialog">
    <q-card class="w-full max-w-[820px] flex flex-col" data-test="customer-upsert-dialog">
      <q-form class="flex flex-col min-h-0" @submit="onSubmit" @validation-error="onInvalid">
        <div class="flex items-start gap-2 px-4 pt-4">
          <div class="flex flex-col">
            <span class="text-xl font-bold">{{ title }}</span>
            <span v-if="form.name || form.code" class="text-sm text-muted" data-test="subtitle">
              {{ form.name }} · Kód: {{ form.code }}
            </span>
          </div>
          <q-btn flat round icon="close" v-close-popup class="ml-auto" />
        </div>

        <q-tabs v-model="tab" dense align="left" active-color="primary" class="mt-2">
          <q-tab
            v-for="item in TABS"
            :key="item.name"
            :name="item.name"
            :icon="item.icon"
            :label="item.label"
            :data-test="`dialog-tab-${item.name}`"
            no-caps
          />
        </q-tabs>
        <q-separator />

        <q-tab-panels v-model="tab" keep-alive class="bg-transparent max-h-[65vh] overflow-auto">
          <q-tab-panel name="identity">
            <CustomerUpsertIdentityTab v-model="form" />
          </q-tab-panel>
          <q-tab-panel name="terms">
            <CustomerUpsertTermsTab v-model="form" :customer-groups="customerGroups" />
          </q-tab-panel>
          <q-tab-panel name="flags">
            <CustomerUpsertFlagsTab v-model="form" />
          </q-tab-panel>
        </q-tab-panels>

        <q-separator />
        <div class="flex items-center gap-2 p-3">
          <span class="text-xs text-muted mr-auto">Změny se projeví okamžitě po uložení</span>
          <q-btn flat label="Zrušit" v-close-popup />
          <q-btn
            type="submit"
            unelevated
            color="primary"
            :loading="loading"
            :label="submitLabel"
            class="min-w-[8rem]"
          />
        </div>
      </q-form>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import type { CustomerCreateOrUpdateSchema, CustomerGroupSchema } from '@/client'
import CustomerUpsertFlagsTab from '@/components/customer/CustomerUpsertFlagsTab.vue'
import CustomerUpsertIdentityTab from '@/components/customer/CustomerUpsertIdentityTab.vue'
import CustomerUpsertTermsTab from '@/components/customer/CustomerUpsertTermsTab.vue'

export type CustomerDialogTab = 'identity' | 'terms' | 'flags'

const TABS: { name: CustomerDialogTab; label: string; icon: string }[] = [
  { name: 'identity', label: 'Základní údaje a adresa', icon: 'sym_o_badge' },
  { name: 'terms', label: 'Obchodní podmínky', icon: 'sym_o_handshake' },
  { name: 'flags', label: 'Nastavení a příznaky', icon: 'sym_o_toggle_on' },
]

const showDialog = defineModel<boolean>('show', { default: false })
const form = defineModel<CustomerCreateOrUpdateSchema>({ required: true })
const tab = defineModel<CustomerDialogTab>('tab', { default: 'identity' })

withDefaults(
  defineProps<{
    title?: string
    submitLabel?: string
    loading?: boolean
    customerGroups?: CustomerGroupSchema[]
  }>(),
  {
    title: 'Zákazník',
    submitLabel: 'uložit',
    loading: false,
    customerGroups: () => [],
  },
)

const emit = defineEmits<{
  (e: 'submit', body: CustomerCreateOrUpdateSchema): void
}>()

const onSubmit = () => {
  emit('submit', { ...form.value })
}

// required fields live on the first two tabs - jump to the one with the problem
const onInvalid = () => {
  const f = form.value
  tab.value = f.code && f.name && f.customer_type && f.state ? 'terms' : 'identity'
}
</script>
