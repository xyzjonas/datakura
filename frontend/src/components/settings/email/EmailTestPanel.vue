<template>
  <section>
    <div class="p-4 flex flex-col gap-3">
      <h3 class="font-semibold uppercase text-sm">Test připojení a odeslání</h3>
      <q-banner v-if="!configured || dirty" rounded class="bg-light-orange text-orange-9">
        {{
          configured
            ? 'Nejdřív uložte změny - test používá uloženou konfiguraci.'
            : 'Nejdřív uložte server a adresu odesílatele účtu - test používá uloženou konfiguraci.'
        }}
      </q-banner>

      <div class="flex items-center gap-3">
        <q-btn
          outline
          color="primary"
          label="otestovat připojení"
          :loading="testingConnection"
          :disable="!usable"
          data-test="email-test-connection"
          @click="testConnection"
        />
        <span class="text-sm text-muted">Připojí se a přihlásí k serveru, nic neodesílá.</span>
      </div>

      <q-separator />

      <q-form class="flex flex-col gap-3" @submit="send">
        <q-input
          v-model.trim="to"
          outlined
          dense
          label="Příjemci"
          hint="Více adres oddělte čárkou"
          :rules="[rules.notEmpty]"
          data-test="email-test-to"
        />
        <q-input
          v-model.trim="subject"
          outlined
          dense
          label="Předmět"
          :rules="[rules.notEmpty]"
          data-test="email-test-subject"
        />
        <q-input
          v-model="body"
          outlined
          dense
          type="textarea"
          autogrow
          label="Text zprávy"
          data-test="email-test-body"
        />
        <q-file
          v-model="files"
          outlined
          dense
          multiple
          append
          use-chips
          label="Přílohy"
          data-test="email-test-files"
        >
          <template #prepend><q-icon name="sym_o_attach_file" /></template>
        </q-file>
        <div>
          <q-btn-toggle
            v-model="execution"
            unelevated
            toggle-color="primary"
            :options="EXECUTION_OPTIONS"
            data-test="email-test-execution"
          />
          <p class="mt-1 text-xs text-muted">
            Na pozadí: přes frontu a Celery worker. Přímo: odešle se v rámci požadavku, bez fronty a
            workeru.
          </p>
        </div>
        <div>
          <q-btn
            type="submit"
            unelevated
            color="primary"
            label="odeslat testovací e-mail"
            :loading="sending"
            :disable="!usable"
            data-test="email-test-send"
          />
        </div>
      </q-form>

      <q-banner
        v-if="result"
        rounded
        :class="result.ok ? 'bg-light-green text-green-9' : 'bg-light-red text-red-9'"
        data-test="email-test-result"
      >
        {{ result.message }}
      </q-banner>
    </div>
  </section>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesEmailGetEmailJob,
  warehouseApiRoutesEmailTestEmailConnection,
  warehouseApiRoutesEmailTestEmailSend,
} from '@/client'
import { useApi } from '@/composables/use-api'
import { rules } from '@/utils/rules'
import type { EmailAccountSchema } from '@/client'
import { computed, ref } from 'vue'

const POLL_INTERVAL_MS = 1000
const MAX_POLLS = 60

const EXECUTION_OPTIONS = [
  { label: 'Na pozadí (fronta)', value: 'queue' },
  { label: 'Přímo (bez fronty)', value: 'in_process' },
]

const { onResponse } = useApi()
const props = defineProps<{
  account: EmailAccountSchema
  /** unsaved edits of the account: the test would run against the stored config */
  dirty?: boolean
}>()

const usable = computed(() => props.account.is_configured && !props.dirty)
const configured = computed(() => props.account.is_configured)

const to = ref('')
const subject = ref('Test e-mailu z Datakury')
const body = ref('Tento e-mail byl odeslán z nastavení Datakury.')
const files = ref<File[]>([])
const execution = ref<'queue' | 'in_process'>('queue')
const testingConnection = ref(false)
const sending = ref(false)
const result = ref<{ ok: boolean; message: string } | null>(null)

const testConnection = async () => {
  testingConnection.value = true
  result.value = null
  try {
    const response = onResponse(
      await warehouseApiRoutesEmailTestEmailConnection({ path: { account_id: props.account.id } }),
    )
    result.value = response
      ? { ok: true, message: 'Připojení k serveru je v pořádku.' }
      : { ok: false, message: 'Připojení k serveru se nezdařilo.' }
  } finally {
    testingConnection.value = false
  }
}

const waitForJob = async (jobId: string) => {
  for (let i = 0; i < MAX_POLLS; i++) {
    const status = onResponse(await warehouseApiRoutesEmailGetEmailJob({ path: { job_id: jobId } }))
    if (!status) return { ok: false, message: 'Stav odeslání se nepodařilo zjistit.' }
    const { state, error } = status.data
    if (state === 'succeeded') return { ok: true, message: 'E-mail odeslán (přes frontu).' }
    if (state === 'failed') return { ok: false, message: `Odeslání selhalo: ${error}` }
    await new Promise((resolve) => setTimeout(resolve, POLL_INTERVAL_MS))
  }
  return { ok: false, message: 'Worker úlohu nezpracoval včas - běží Celery worker a fronta?' }
}

const send = async () => {
  sending.value = true
  result.value = null
  try {
    const response = onResponse(
      await warehouseApiRoutesEmailTestEmailSend({
        body: {
          to: to.value
            .split(',')
            .map((address) => address.trim())
            .filter(Boolean),
          subject: subject.value,
          body: body.value,
          execution: execution.value,
          account_id: props.account.id,
          files: files.value,
        },
      }),
    )
    if (!response) {
      result.value = { ok: false, message: 'Odeslání selhalo.' }
    } else if (response.data.job_id) {
      result.value = await waitForJob(response.data.job_id)
    } else {
      result.value = { ok: true, message: 'E-mail odeslán (přímo).' }
    }
  } finally {
    sending.value = false
  }
}
</script>
