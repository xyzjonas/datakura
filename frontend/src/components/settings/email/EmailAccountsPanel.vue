<template>
  <section>
    <div class="flex items-center gap-3 mb-3">
      <h2 class="text-lg font-semibold uppercase">E-mailové účty</h2>
      <q-btn
        v-if="!adding"
        outline
        color="primary"
        icon="sym_o_add"
        label="přidat účet"
        class="ml-auto"
        data-test="email-add-account"
        @click="adding = true"
      />
    </div>
    <div class="flex flex-col gap-4">
      <q-inner-loading :showing="loading" />
      <EmailAccountForm
        v-for="(account, index) in accounts"
        :key="account.id"
        v-model="accounts[index]"
        @changed="reload"
      />
      <div v-if="adding" class="flex flex-col gap-2" data-test="email-new-account">
        <EmailAccountForm :model-value="null" @changed="created" />
        <div>
          <q-btn flat color="secondary" label="zrušit" @click="adding = false" />
        </div>
      </div>
      <p v-if="!loading && !accounts.length && !adding" class="text-muted">
        Zatím není nastaven žádný účet - přidejte první.
      </p>
    </div>
  </section>
</template>

<script setup lang="ts">
import { warehouseApiRoutesEmailGetEmailAccounts, type EmailAccountSchema } from '@/client'
import { useApi } from '@/composables/use-api'
import { loadEmailAccounts } from '@/composables/use-email-accounts'
import { onMounted, ref } from 'vue'
import EmailAccountForm from './EmailAccountForm.vue'

const { onResponse } = useApi()

const accounts = ref<EmailAccountSchema[]>([])
const loading = ref(false)
const adding = ref(false)

const reload = async () => {
  loading.value = true
  try {
    const response = onResponse(await warehouseApiRoutesEmailGetEmailAccounts())
    if (response?.data) accounts.value = response.data
    // the dropdowns (templates, dialogs) show the same accounts
    void loadEmailAccounts()
  } finally {
    loading.value = false
  }
}

const created = async () => {
  adding.value = false
  await reload()
}

onMounted(reload)
</script>
