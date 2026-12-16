<template>
  <section>
    <div class="flex items-center gap-2 mb-3">
      <h2 class="text-lg font-semibold uppercase">E-mailové účty</h2>
      <q-tabs
        v-model="active"
        dense
        align="left"
        active-color="primary"
        indicator-color="primary"
        class="ml-4 min-w-0"
        data-test="email-tabs"
      >
        <q-tab
          v-for="account in accounts"
          :key="account.id"
          :name="account.id"
          :label="account.name"
          no-caps
          :data-test="`email-tab-${account.id}`"
        />
        <q-tab v-if="adding" :name="NEW_TAB" label="Nový účet" no-caps data-test="email-tab-new" />
      </q-tabs>
      <q-btn
        flat
        dense
        round
        icon="sym_o_add"
        color="primary"
        :disable="adding"
        data-test="email-add-account"
        @click="startAdding"
      >
        <q-tooltip>Přidat účet</q-tooltip>
      </q-btn>
    </div>

    <q-inner-loading :showing="loading" />
    <q-card v-if="active !== null" flat bordered class="rounded-md" data-test="email-account-card">
      <EmailAccountForm
        :key="active"
        v-model="current"
        v-model:dirty="dirty"
        @changed="reload"
        @created="created"
      />
      <template v-if="current">
        <q-separator />
        <EmailTestPanel :key="current.id" :account="current" :dirty="dirty" />
      </template>
    </q-card>
    <p v-else-if="!loading" class="text-muted">Zatím není nastaven žádný účet - přidejte první.</p>
  </section>
</template>

<script setup lang="ts">
import { warehouseApiRoutesEmailGetEmailAccounts, type EmailAccountSchema } from '@/client'
import { useApi } from '@/composables/use-api'
import { loadEmailAccounts } from '@/composables/use-email-accounts'
import { computed, onMounted, ref } from 'vue'
import EmailAccountForm from './EmailAccountForm.vue'
import EmailTestPanel from './EmailTestPanel.vue'

const NEW_TAB = 'new'

const { onResponse } = useApi()

const accounts = ref<EmailAccountSchema[]>([])
const loading = ref(false)
const adding = ref(false)
const active = ref<number | typeof NEW_TAB | null>(null)
const dirty = ref(false)

// the account edited in the visible tab (null = the not yet saved new one)
const current = computed<EmailAccountSchema | null>({
  get: () => accounts.value.find((account) => account.id === active.value) ?? null,
  set: (account) => {
    const index = accounts.value.findIndex((item) => item.id === account?.id)
    if (account && index >= 0) accounts.value[index] = account
  },
})

const startAdding = () => {
  adding.value = true
  active.value = NEW_TAB
}

const reload = async () => {
  loading.value = true
  try {
    const response = onResponse(await warehouseApiRoutesEmailGetEmailAccounts())
    if (response?.data) accounts.value = response.data
    // the dropdowns (templates, dialogs) show the same accounts
    void loadEmailAccounts()
    // keep the tab, fall back to the first account when it is gone
    const exists = accounts.value.some((account) => account.id === active.value)
    if (!exists && !(adding.value && active.value === NEW_TAB)) {
      active.value = accounts.value[0]?.id ?? null
    }
  } finally {
    loading.value = false
  }
}

const created = async (id: number) => {
  adding.value = false
  await reload()
  active.value = id
}

onMounted(reload)
</script>
