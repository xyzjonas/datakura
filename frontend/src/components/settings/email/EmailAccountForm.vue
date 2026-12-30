<template>
  <section data-test="email-account">
    <q-form class="p-4 flex flex-col gap-3" @submit="save">
      <div class="flex items-center gap-3">
        <q-input
          v-model.trim="form.name"
          outlined
          dense
          label="Název účtu"
          class="flex-1"
          hide-bottom-space
          :rules="[rules.notEmpty]"
          data-test="email-name"
        />
        <q-badge v-if="model?.is_default" color="primary" label="výchozí" />
        <q-checkbox
          v-else
          v-model="form.is_default"
          label="nastavit jako výchozí"
          data-test="email-is-default"
        />
      </div>
      <div class="flex gap-3">
        <q-input
          v-model.trim="form.host"
          outlined
          dense
          label="Server (SMTP)"
          class="flex-1"
          hide-bottom-space
          :rules="[rules.notEmpty]"
          data-test="email-host"
        />
        <q-input
          v-model.number="form.port"
          outlined
          dense
          type="number"
          label="Port"
          class="w-32"
          hide-bottom-space
          :rules="[rules.notEmpty]"
          data-test="email-port"
        />
      </div>
      <q-btn-toggle
        v-model="form.security"
        unelevated
        toggle-color="primary"
        :options="SECURITY_OPTIONS"
        data-test="email-security"
      />
      <div class="flex gap-3">
        <q-input
          v-model.trim="form.username"
          outlined
          dense
          label="Uživatel"
          class="flex-1"
          hide-bottom-space
          autocomplete="off"
          data-test="email-username"
        />
        <q-input
          v-model="password"
          outlined
          dense
          type="password"
          label="Heslo"
          class="flex-1"
          hide-bottom-space
          autocomplete="new-password"
          :placeholder="passwordState === 'stored' ? '••••••••' : undefined"
          :hint="passwordUi.hint"
          data-test="email-password"
        >
          <template #prepend>
            <q-icon
              :name="passwordUi.icon"
              :color="passwordUi.color"
              size="xs"
              data-test="email-password-state"
              :data-state="passwordState"
            >
              <q-tooltip>{{ passwordUi.tooltip }}</q-tooltip>
            </q-icon>
          </template>
          <template v-if="model?.has_password" #append>
            <q-btn
              flat
              dense
              round
              icon="sym_o_delete"
              size="sm"
              :color="clearPassword ? 'negative' : undefined"
              data-test="email-clear-password"
              @click="clearPassword = !clearPassword"
            >
              <q-tooltip>Smazat uložené heslo</q-tooltip>
            </q-btn>
          </template>
        </q-input>
      </div>
      <div class="flex gap-3">
        <q-input
          v-model.trim="form.from_email"
          outlined
          dense
          label="Adresa odesílatele"
          class="flex-1"
          hide-bottom-space
          :rules="[rules.notEmpty]"
          data-test="email-from-email"
        />
        <q-input
          v-model.trim="form.from_name"
          outlined
          dense
          label="Jméno odesílatele"
          class="flex-1"
          hide-bottom-space
          data-test="email-from-name"
        />
      </div>
      <div class="flex gap-3">
        <q-input
          v-model.trim="form.reply_to"
          outlined
          dense
          label="Odpovědět na (volitelné)"
          class="flex-1"
          hide-bottom-space
          data-test="email-reply-to"
        />
        <q-input
          v-model.number="form.timeout"
          outlined
          dense
          type="number"
          label="Timeout (s)"
          class="w-32"
          hide-bottom-space
          data-test="email-timeout"
        />
      </div>
      <div class="flex gap-2">
        <q-btn
          type="submit"
          unelevated
          :color="changed ? 'primary' : 'positive'"
          :label="changed ? 'uložit' : 'uloženo'"
          :icon="changed ? undefined : 'sym_o_check'"
          :loading="saving"
          :disable="!changed"
          data-test="email-save"
        />
        <q-btn
          v-if="model"
          flat
          color="negative"
          label="smazat"
          class="ml-auto"
          :loading="deleting"
          data-test="email-delete"
          @click="remove"
        />
      </div>
    </q-form>
  </section>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesEmailCreateEmailAccount,
  warehouseApiRoutesEmailDeleteEmailAccount,
  warehouseApiRoutesEmailUpdateEmailAccount,
  type EmailAccountSchema,
  type EmailAccountCreateSchema,
} from '@/client'
import { useApi } from '@/composables/use-api'
import { rules } from '@/utils/rules'
import { useQuasar } from 'quasar'
import { computed, reactive, ref, watch } from 'vue'

const SECURITY_OPTIONS = [
  { label: 'STARTTLS', value: 'starttls' },
  { label: 'SSL/TLS', value: 'ssl' },
  { label: 'Žádné', value: 'none' },
]

// null = a new account that does not exist yet
const model = defineModel<EmailAccountSchema | null>({ required: true })
// any change the siblings have to know about (the default moves, an account is gone)
const emit = defineEmits<{ changed: []; created: [id: number] }>()
// unsaved edits - the test below uses the stored config only
const dirty = defineModel<boolean>('dirty', { default: false })

const { onResponse } = useApi()
const $q = useQuasar()

const FIELDS = [
  'name',
  'host',
  'port',
  'username',
  'security',
  'timeout',
  'from_email',
  'from_name',
  'reply_to',
] as const

const form = reactive({
  name: '',
  host: '',
  port: 587,
  username: '',
  security: 'starttls' as EmailAccountSchema['security'],
  timeout: 30,
  from_email: '',
  from_name: '',
  reply_to: '',
  is_default: false,
})
// never filled from the server - empty = keep the stored one
const password = ref('')
const clearPassword = ref(false)
const saving = ref(false)
const deleting = ref(false)

watch(
  model,
  (account) => {
    if (!account) return
    for (const field of FIELDS) Object.assign(form, { [field]: account[field] })
    form.is_default = account.is_default
    password.value = ''
    clearPassword.value = false
  },
  { immediate: true },
)

type PasswordState = 'stored' | 'unset' | 'replace' | 'clear'

const passwordState = computed<PasswordState>(() => {
  if (clearPassword.value) return 'clear'
  if (password.value !== '') return 'replace'
  return model.value?.has_password ? 'stored' : 'unset'
})

const PASSWORD_UI: Record<
  PasswordState,
  { icon: string; color: string; tooltip: string; hint: string }
> = {
  stored: {
    icon: 'sym_o_lock',
    color: 'positive',
    tooltip: 'Heslo je uloženo',
    hint: 'Uloženo – nechte prázdné pro ponechání',
  },
  unset: {
    icon: 'sym_o_lock_open',
    color: 'grey',
    tooltip: 'Heslo není nastaveno',
    hint: 'Heslo nenastaveno',
  },
  replace: {
    icon: 'sym_o_lock_reset',
    color: 'primary',
    tooltip: 'Bude nahrazeno novým heslem',
    hint: 'Bude nahrazeno novým heslem',
  },
  clear: {
    icon: 'sym_o_lock_open',
    color: 'negative',
    tooltip: 'Uložené heslo bude smazáno',
    hint: 'Uložené heslo bude smazáno',
  },
}

const passwordUi = computed(() => PASSWORD_UI[passwordState.value])

const changed = computed(
  () =>
    !model.value ||
    password.value !== '' ||
    clearPassword.value ||
    form.is_default !== model.value.is_default ||
    FIELDS.some((field) => form[field] !== model.value?.[field]),
)

watch(changed, (value) => (dirty.value = value), { immediate: true })

const save = async () => {
  saving.value = true
  try {
    const body: EmailAccountCreateSchema = { ...form }
    if (clearPassword.value) body.password = ''
    else if (password.value) body.password = password.value
    const accountId = model.value?.id
    const response = onResponse(
      accountId === undefined
        ? await warehouseApiRoutesEmailCreateEmailAccount({ body })
        : await warehouseApiRoutesEmailUpdateEmailAccount({
            path: { account_id: accountId },
            body,
          }),
    )
    if (response?.data) {
      if (accountId !== undefined) {
        model.value = response.data
        emit('changed')
      } else emit('created', response.data.id)
      $q.notify({ type: 'positive', message: 'E-mailový účet uložen' })
    }
  } finally {
    saving.value = false
  }
}

const remove = async () => {
  if (!model.value) return
  deleting.value = true
  try {
    const ok = onResponse(
      await warehouseApiRoutesEmailDeleteEmailAccount({ path: { account_id: model.value.id } }),
    )
    if (ok) {
      $q.notify({ type: 'positive', message: 'E-mailový účet smazán' })
      emit('changed')
    }
  } finally {
    deleting.value = false
  }
}
</script>
