<template>
  <q-table
    :rows="accounts"
    :columns="columns"
    :loading="loading"
    loading-label="Načítám"
    flat
    v-model:pagination="pagination"
    @request="onPaginationChange"
    no-data-label="Žádné bankovní účty nenalezeny"
    :rows-per-page-options="[10, 30, 50, 100]"
    class="bg-transparent"
  >
    <template #top-left>
      <SearchInput
        v-model="search"
        placeholder="Vyhledat bankovní účet"
        clearable
        :debounce="300"
      ></SearchInput>
    </template>

    <template #top-right>
      <q-btn color="primary" unelevated label="vytvořit" icon="add" @click="openCreateForm" />
    </template>

    <template #body-cell-actions="props">
      <q-td auto-width>
        <div class="flex items-center gap-3 flex-nowrap">
          <q-btn flat dense round icon="edit" size="sm" @click="openEditForm(props.row)">
            <q-tooltip>Upravit</q-tooltip>
          </q-btn>
          <q-btn
            flat
            dense
            round
            icon="delete"
            size="sm"
            color="negative"
            @click="removeAccount(props.row)"
          >
            <q-tooltip>Smazat</q-tooltip>
          </q-btn>
        </div>
      </q-td>
    </template>

    <template #body-cell-name="props">
      <q-td>
        <span class="font-bold light:text-primary dark:text-light">{{ props.row.name }}</span>
      </q-td>
    </template>
  </q-table>

  <BankAccountUpsertDialog
    v-model:show="showCreateDialog"
    v-model="accountForm"
    title="Vytvořit bankovní účet"
    submit-label="vytvořit"
    :loading="creating"
    @submit="createAccount"
  />

  <BankAccountUpsertDialog
    v-model:show="showEditDialog"
    v-model="accountForm"
    title="Upravit bankovní účet"
    submit-label="uložit"
    :loading="saving"
    @submit="updateAccount"
  />
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesBankAccountsCreateBankAccount,
  warehouseApiRoutesBankAccountsDeleteBankAccount,
  warehouseApiRoutesBankAccountsGetBankAccounts,
  warehouseApiRoutesBankAccountsUpdateBankAccount,
  type BankAccountCreateOrUpdateSchema,
  type BankAccountSchema,
} from '@/client'
import SearchInput from '@/components/SearchInput.vue'
import { useApi } from '@/composables/use-api'
import { type QTableColumn, type QTableProps } from 'quasar'
import { onMounted, ref, watch } from 'vue'
import BankAccountUpsertDialog from './BankAccountUpsertDialog.vue'

const { onResponse } = useApi()

const pagination = ref<NonNullable<QTableProps['pagination']>>({
  rowsPerPage: 20,
  page: 1,
  rowsNumber: 0,
})

const accounts = ref<BankAccountSchema[]>([])
const search = ref('')
const loading = ref(false)
const creating = ref(false)
const saving = ref(false)

const showCreateDialog = ref(false)
const showEditDialog = ref(false)
const editingAccount = ref<BankAccountSchema | null>(null)

const createDefaultForm = (): BankAccountCreateOrUpdateSchema => ({
  name: '',
  account_number: '',
  iban: '',
  bank_code: '',
  bank_name: '',
  swift: '',
  currency: 'CZK',
  note: '',
})

const accountForm = ref<BankAccountCreateOrUpdateSchema>(createDefaultForm())

const fetchAccounts = async () => {
  loading.value = true
  try {
    const res = await warehouseApiRoutesBankAccountsGetBankAccounts({
      query: {
        page: Number(pagination.value.page),
        page_size: Number(pagination.value.rowsPerPage),
        search_term: search.value,
      },
    })
    if (res.data?.data) {
      accounts.value = res.data.data
      pagination.value.rowsNumber = res.data.count
    }
  } finally {
    setTimeout(() => (loading.value = false), 300)
  }
}

const onPaginationChange = async (requestProp: { pagination: QTableProps['pagination'] }) => {
  if (!requestProp.pagination) {
    return
  }
  pagination.value = requestProp.pagination
  await fetchAccounts()
}

watch(search, fetchAccounts)

onMounted(fetchAccounts)

const openCreateForm = () => {
  editingAccount.value = null
  accountForm.value = createDefaultForm()
  showCreateDialog.value = true
}

const openEditForm = (account: BankAccountSchema) => {
  editingAccount.value = account
  accountForm.value = {
    name: account.name,
    account_number: account.account_number,
    iban: account.iban,
    bank_code: account.bank_code,
    bank_name: account.bank_name,
    swift: account.swift,
    currency: account.currency,
    note: account.note,
  }
  showEditDialog.value = true
}

const createAccount = async (body: BankAccountCreateOrUpdateSchema) => {
  creating.value = true
  try {
    const result = await warehouseApiRoutesBankAccountsCreateBankAccount({
      body,
    })
    const response = onResponse(result)
    if (response?.data) {
      showCreateDialog.value = false
      await fetchAccounts()
    }
  } finally {
    creating.value = false
  }
}

const updateAccount = async (body: BankAccountCreateOrUpdateSchema) => {
  if (!editingAccount.value) {
    return
  }

  saving.value = true
  try {
    const result = await warehouseApiRoutesBankAccountsUpdateBankAccount({
      path: { account_id: editingAccount.value.id },
      body,
    })
    const response = onResponse(result)
    if (response?.data) {
      showEditDialog.value = false
      await fetchAccounts()
    }
  } finally {
    saving.value = false
  }
}

const removeAccount = async (account: BankAccountSchema) => {
  const result = await warehouseApiRoutesBankAccountsDeleteBankAccount({
    path: { account_id: account.id },
  })
  const response = onResponse(result)
  if (response?.success) {
    await fetchAccounts()
  }
}

const columns: QTableColumn[] = [
  {
    name: 'actions',
    field: 'id',
    label: 'Akce',
    align: 'left',
  },
  {
    name: 'name',
    field: 'name',
    label: 'Název',
    align: 'left',
  },
  {
    name: 'account',
    field: (row: BankAccountSchema) =>
      row.account_number
        ? `${row.account_number}${row.bank_code ? '/' + row.bank_code : ''}`
        : row.iban,
    label: 'Účet',
    align: 'left',
  },
  {
    name: 'currency',
    field: 'currency',
    label: 'Měna',
    align: 'left',
  },
  {
    name: 'bank_name',
    field: 'bank_name',
    label: 'Banka',
    align: 'left',
  },
]
</script>
