<template>
  <q-dialog v-model="show" @before-show="load">
    <q-card class="w-[40rem] max-w-full" data-test="email-gate-dialog">
      <q-card-section class="flex items-center gap-2 pb-0">
        <span class="text-xl uppercase">{{ title }}</span>
        <q-btn v-close-popup flat round icon="close" class="ml-auto" />
      </q-card-section>

      <q-card-section v-if="loading" class="flex justify-center">
        <q-spinner size="2rem" color="primary" />
      </q-card-section>

      <q-form v-else-if="draft" @submit="submit">
        <q-card-section class="flex flex-col gap-3">
          <!-- what the confirmation itself does -->
          <div v-if="$slots.default" class="text-sm">
            <slot />
          </div>

          <q-banner
            v-if="!draft.smtp_configured"
            rounded
            class="bg-light-orange text-orange-9"
            data-test="email-gate-no-smtp"
          >
            E-mailový server není nastaven, e-mail nelze odeslat.
            <template #action>
              <q-btn flat dense label="nastavit server" :to="settingsLink('email')" />
            </template>
          </q-banner>

          <q-banner
            v-else-if="!draft.applies"
            rounded
            class="bg-grey-2 text-grey-8"
            data-test="email-gate-skipped"
          >
            E-mail se neodesílá: {{ draft.reason }}
          </q-banner>

          <template v-if="draft.applies && draft.smtp_configured">
            <q-checkbox
              v-if="draft.confirms"
              v-model="sendEmail"
              label="odeslat e-mail s dokumentem"
              data-test="email-gate-send-toggle"
            />

            <template v-if="sendEmail">
              <div class="flex gap-3">
                <q-input
                  v-model.trim="form.from_name"
                  outlined
                  dense
                  label="Odesílatel - jméno"
                  class="flex-1"
                  data-test="email-gate-from-name"
                />
                <q-input
                  v-model.trim="form.from_email"
                  outlined
                  dense
                  type="email"
                  label="Odesílatel - e-mail"
                  class="flex-1"
                  :rules="[rules.notEmpty]"
                  data-test="email-gate-from-email"
                />
              </div>
              <q-input
                v-model.trim="to"
                outlined
                dense
                label="Příjemci"
                hint="Více adres oddělte čárkou"
                :rules="[rules.notEmpty]"
                data-test="email-gate-to"
              />
              <q-input
                v-model.trim="form.subject"
                outlined
                dense
                label="Předmět"
                :rules="[rules.notEmpty]"
                data-test="email-gate-subject"
              />
              <q-input
                v-model="form.body"
                outlined
                dense
                type="textarea"
                autogrow
                label="Text zprávy"
                data-test="email-gate-body"
              />

              <!-- attachment, looks like in a mail client; click renders the PDF -->
              <div class="flex items-center gap-2">
                <q-icon name="sym_o_attach_file" class="text-muted" />
                <q-btn
                  flat
                  dense
                  no-caps
                  color="primary"
                  icon="sym_o_picture_as_pdf"
                  :label="draft.attachment.label"
                  :loading="previewing"
                  data-test="email-gate-attachment"
                  @click="openPreview"
                >
                  <q-tooltip :offset="[0, 10]">Otevřít náhled dokumentu v novém okně</q-tooltip>
                </q-btn>
              </div>
            </template>
          </template>

          <div class="text-xs text-muted" data-test="email-gate-hint">
            {{ trigger }}
            Předvyplněné hodnoty a vzhled dokumentu nastavíte v
            <router-link
              :to="settingsLink('email-templates')"
              class="text-primary"
              @click="show = false"
              >nastavení e-mailových šablon</router-link
            >
            a
            <router-link :to="settingsLink('documents')" class="text-primary" @click="show = false"
              >šablon dokumentů</router-link
            >.
          </div>
        </q-card-section>

        <q-card-actions align="right" class="px-4 pb-4">
          <q-btn v-close-popup flat color="secondary" label="zrušit" />
          <q-btn
            v-if="draft.confirms || draft.applies"
            type="submit"
            unelevated
            color="positive"
            :icon="submitIcon"
            :label="submitLabel"
            :loading="sending"
            :disable="sendEmail && !draft.smtp_configured"
            data-test="email-gate-submit"
          />
        </q-card-actions>
      </q-form>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesGateEmailsGetEmailDocument,
  warehouseApiRoutesGateEmailsGetEmailDraft,
  warehouseApiRoutesGateEmailsSendGateEmail,
  type EmailDraftSchema,
  type EmailGate,
  type EmailGateDispatchSchema,
} from '@/client'
import { useApi } from '@/composables/use-api'
import { useQuasar } from 'quasar'
import { computed, reactive, ref } from 'vue'

const props = defineProps<{
  gate: EmailGate
  recordCode: string
  // gates that confirm the record: what the confirmation button says without a mail
  confirmLabel?: string
}>()

const emit = defineEmits<{ done: [result: EmailGateDispatchSchema] }>()
const show = defineModel<boolean>('show', { default: false })

const { onResponse } = useApi()
const $q = useQuasar()

const TRIGGERS: Record<EmailGate, string> = {
  inbound_order: 'E-mail se nabízí při potvrzení objednávky dodavatele, který ho má zapnutý.',
  offer: 'E-mail s nabídkou odešlete kdykoli tlačítkem v hlavičce stránky.',
  outbound_order: 'E-mail s potvrzením se nabízí při potvrzení přijaté objednávky.',
  delivery_note: 'Dodací list se e-mailem posílá, když si zákazník zboží vyzvedává osobně.',
  invoice: 'E-mail s fakturou odešlete kdykoli tlačítkem na stránce faktury.',
}

const rules = { notEmpty: (v: string) => !!v?.trim() || 'Povinné pole' }

const draft = ref<EmailDraftSchema | null>(null)
const loading = ref(false)
const sending = ref(false)
const previewing = ref(false)
const sendEmail = ref(true)
const to = ref('')
const form = reactive({ from_name: '', from_email: '', subject: '', body: '' })

const trigger = computed(() => TRIGGERS[props.gate])
const title = computed(() => {
  if (!draft.value) return 'E-mail'
  return draft.value.confirms ? `Potvrdit - ${draft.value.label}` : `Odeslat - ${draft.value.label}`
})
const submitIcon = computed(() => (sendEmail.value ? 'sym_o_send' : 'sym_o_check'))
const submitLabel = computed(() => {
  if (sendEmail.value) return draft.value?.confirms ? 'potvrdit a odeslat' : 'odeslat'
  return props.confirmLabel ?? 'potvrdit'
})

const settingsLink = (tab: string) => ({ name: 'settings', query: { tab } })

const load = async () => {
  loading.value = true
  draft.value = null
  try {
    const response = onResponse(
      await warehouseApiRoutesGateEmailsGetEmailDraft({
        path: { gate: props.gate, record_code: props.recordCode },
      }),
    )
    if (!response?.data) {
      show.value = false
      return
    }
    const data = response.data
    draft.value = data
    to.value = data.to.join(', ')
    form.from_name = data.from_name
    form.from_email = data.from_email
    form.subject = data.subject
    form.body = data.body
    // a gate that does not apply only confirms
    sendEmail.value = data.applies && data.smtp_configured
  } finally {
    loading.value = false
  }
}

const openPreview = async () => {
  previewing.value = true
  try {
    const response = await warehouseApiRoutesGateEmailsGetEmailDocument({
      path: { gate: props.gate, record_code: props.recordCode },
    })
    const data = onResponse(response)
    if (data) window.open(URL.createObjectURL(data as unknown as Blob), '_blank')
  } finally {
    previewing.value = false
  }
}

const submit = async () => {
  sending.value = true
  try {
    const response = onResponse(
      await warehouseApiRoutesGateEmailsSendGateEmail({
        path: { gate: props.gate, record_code: props.recordCode },
        body: sendEmail.value
          ? {
              send_email: true,
              to: to.value
                .split(/[,;\s]+/)
                .map((address) => address.trim())
                .filter(Boolean),
              subject: form.subject,
              body: form.body,
              from_email: form.from_email,
              from_name: form.from_name,
            }
          : { send_email: false },
      }),
    )
    if (!response?.data) return
    $q.notify({
      type: 'positive',
      message: response.data.email
        ? 'E-mail byl zařazen k odeslání'
        : 'Hotovo, e-mail nebyl odeslán',
    })
    show.value = false
    emit('done', response.data)
  } finally {
    sending.value = false
  }
}
</script>
