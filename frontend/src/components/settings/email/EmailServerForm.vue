<template>
  <section>
    <h2 class="text-lg font-semibold uppercase mb-3">Poštovní server</h2>
    <q-card flat bordered class="rounded-md">
      <q-form class="p-4 flex flex-col gap-3" @submit="save">
        <div class="flex gap-3">
          <q-input
            v-model.trim="form.host"
            outlined
            dense
            label="Server (SMTP)"
            class="flex-1"
            hide-bottom-space
            :loading="loading"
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
            :hint="passwordHint"
            data-test="email-password"
          >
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
        <div>
          <q-btn
            type="submit"
            unelevated
            color="primary"
            label="uložit"
            :loading="saving"
            :disable="!changed"
            data-test="email-save"
          />
        </div>
      </q-form>
    </q-card>
  </section>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesEmailUpdateEmailSettings,
  type EmailSettingsSchema,
  type EmailSettingsUpdateSchema,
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

const model = defineModel<EmailSettingsSchema | null>({ required: true })
defineProps<{ loading?: boolean }>()

const { onResponse } = useApi()
const $q = useQuasar()

const FIELDS = [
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
  host: '',
  port: 587,
  username: '',
  security: 'starttls' as EmailSettingsSchema['security'],
  timeout: 30,
  from_email: '',
  from_name: '',
  reply_to: '',
})
// never filled from the server - empty = keep the stored one
const password = ref('')
const clearPassword = ref(false)
const saving = ref(false)

watch(
  model,
  (settings) => {
    if (!settings) return
    for (const field of FIELDS) Object.assign(form, { [field]: settings[field] })
    password.value = ''
    clearPassword.value = false
  },
  { immediate: true },
)

const passwordHint = computed(() => {
  if (clearPassword.value) return 'Uložené heslo bude smazáno'
  return model.value?.has_password ? 'Uložené - nechte prázdné pro ponechání' : undefined
})

const changed = computed(
  () =>
    !model.value ||
    password.value !== '' ||
    clearPassword.value ||
    FIELDS.some((field) => form[field] !== model.value?.[field]),
)

const save = async () => {
  saving.value = true
  try {
    const body: EmailSettingsUpdateSchema = { ...form }
    if (clearPassword.value) body.password = ''
    else if (password.value) body.password = password.value
    const response = onResponse(await warehouseApiRoutesEmailUpdateEmailSettings({ body }))
    if (response?.data) {
      model.value = response.data
      $q.notify({ type: 'positive', message: 'Nastavení e-mailu uloženo' })
    }
  } finally {
    saving.value = false
  }
}
</script>
