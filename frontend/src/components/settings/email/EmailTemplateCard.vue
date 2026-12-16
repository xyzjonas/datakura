<template>
  <section :data-test="`email-template-${model.gate}`">
    <q-card flat bordered class="rounded-md">
      <q-form class="p-4 flex flex-col gap-3" @submit="save">
        <div class="flex items-start gap-3">
          <div class="flex-1">
            <h2 class="text-lg font-semibold uppercase">{{ model.label }}</h2>
            <p class="text-sm text-muted">{{ model.trigger }}</p>
          </div>
          <q-toggle
            v-if="model.switchable"
            v-model="form.enabled"
            label="zapnuto"
            data-test="email-template-enabled"
          />
        </div>

        <div class="flex gap-3">
          <q-input
            v-model.trim="form.from_name"
            outlined
            dense
            label="Odesílatel - jméno"
            class="flex-1"
            hide-bottom-space
            data-test="email-template-from-name"
          />
          <q-input
            v-model.trim="form.from_email"
            outlined
            dense
            type="email"
            label="Odesílatel - e-mail"
            class="flex-1"
            hide-bottom-space
            data-test="email-template-from-email"
          />
        </div>
        <q-input
          v-model="form.subject"
          outlined
          dense
          label="Předmět"
          hide-bottom-space
          data-test="email-template-subject"
        />
        <rich-text-editor ref="editor" v-model="form.body" data-test="email-template-body" />
        <div class="text-xs text-muted">
          Zástupné symboly (klepnutím vložíte):
          <span
            v-for="(label, key) in model.placeholders"
            :key="key"
            class="mr-2 cursor-pointer hover:underline"
            :data-test="`email-template-placeholder-${key}`"
            @click="editor?.insertText('{' + key + '}')"
          >
            <code>{{ '{' + key + '}' }}</code> {{ label }}
          </span>
        </div>

        <div class="flex gap-2">
          <q-btn
            type="submit"
            unelevated
            color="primary"
            label="uložit"
            :loading="saving"
            data-test="email-template-save"
          />
          <q-btn
            flat
            color="negative"
            label="obnovit výchozí"
            :loading="resetting"
            data-test="email-template-reset"
            @click="reset"
          />
        </div>
      </q-form>
    </q-card>
  </section>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesGateEmailsResetEmailTemplate,
  warehouseApiRoutesGateEmailsUpdateEmailTemplate,
  type EmailTemplateSchema,
} from '@/client'
import RichTextEditor from '@/components/common/RichTextEditor.vue'
import { useApi } from '@/composables/use-api'
import { useQuasar } from 'quasar'
import { reactive, ref, watch } from 'vue'

const model = defineModel<EmailTemplateSchema>({ required: true })
const { onResponse } = useApi()
const $q = useQuasar()

const editable = (template: EmailTemplateSchema) => ({
  enabled: template.enabled,
  subject: template.subject,
  body: template.body,
  from_email: template.from_email,
  from_name: template.from_name,
})

const form = reactive(editable(model.value))
watch(model, (template) => Object.assign(form, editable(template)))

const editor = ref<InstanceType<typeof RichTextEditor> | null>(null)
const saving = ref(false)
const resetting = ref(false)

const save = async () => {
  saving.value = true
  try {
    const response = onResponse(
      await warehouseApiRoutesGateEmailsUpdateEmailTemplate({
        path: { gate: model.value.gate },
        body: { ...form },
      }),
    )
    if (response?.data) {
      model.value = response.data
      $q.notify({ type: 'positive', message: 'Šablona uložena' })
    }
  } finally {
    saving.value = false
  }
}

const reset = async () => {
  resetting.value = true
  try {
    const response = onResponse(
      await warehouseApiRoutesGateEmailsResetEmailTemplate({ path: { gate: model.value.gate } }),
    )
    if (response?.data) {
      model.value = response.data
      $q.notify({ type: 'positive', message: 'Obnoveny výchozí hodnoty' })
    }
  } finally {
    resetting.value = false
  }
}
</script>
