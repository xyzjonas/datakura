<template>
  <q-dialog v-model="showDialog" position="bottom">
    <q-card class="w-full">
      <div class="p-4">
        <div class="w-full flex items-center mb-4 gap-2">
          <span class="text-2xl uppercase">{{ title }}</span>
          <q-btn flat round icon="close" v-close-popup class="ml-auto" />
        </div>

        <q-form class="flex flex-col gap-3" @submit="onSubmit">
          <q-btn-toggle
            v-model="form.printer_type"
            unelevated
            spread
            no-caps
            toggle-color="primary"
            :options="[
              { label: 'Štítková (Zebra, ZPL)', value: 'zebra' },
              { label: 'Dokumentová (PDF)', value: 'document' },
            ]"
          />

          <template v-if="form.printer_type === 'document'">
            <q-btn-toggle
              v-model="form.protocol"
              unelevated
              spread
              no-caps
              toggle-color="primary"
              :options="[
                { label: 'IPP (CUPS)', value: 'ipp' },
                { label: 'Přímý port (9100)', value: 'raw' },
              ]"
              @update:model-value="onProtocolChange"
            />
            <q-input
              v-if="form.protocol === 'ipp'"
              v-model.trim="form.queue"
              outlined
              label="Fronta (IPP cesta)"
              hint="CUPS: printers/NAZEV_FRONTY, prázdné = ipp/print"
            />
          </template>

          <PrinterDiscovery @select="onDiscovered" />

          <q-input
            v-model.trim="form.code"
            outlined
            label="Kód / Název"
            :rules="[rules.notEmpty]"
            hint="Jednoznačné/unikátní jméno tiskárny"
          />

          <q-input
            v-model.trim="form.description"
            outlined
            type="textarea"
            autogrow
            label="Popis"
            hint="Volitelné"
          />

          <q-input
            v-model.trim="form.ip"
            outlined
            label="IP adresa"
            hint="IP adresa tiskárny v lokální síti"
            :rules="[rules.notEmpty]"
          />

          <q-input
            v-model.number="form.port"
            outlined
            type="number"
            label="Port"
            hint="Přímý tisk: 9100, IPP/CUPS: 631"
            :rules="[rules.notEmpty, rules.atLeastOne]"
          />

          <q-input
            v-model.number="form.dpi"
            outlined
            type="number"
            label="DPI"
            hint="Základní rozlišení tisku v bodech na palec"
          />

          <div class="mt-2 text-sm uppercase font-semibold">Výchozí nastavení tisku</div>
          <PrintOptionsFields v-model="form.defaults" :printer-type="form.printer_type" />

          <div class="mt-2 flex justify-end">
            <q-btn
              type="submit"
              unelevated
              color="primary"
              :loading="loading"
              :label="submitLabel"
              class="h-[3rem] min-w-[10rem]"
            />
          </div>
        </q-form>
      </div>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import type { PrinterCreateOrUpdateSchema } from '@/client'
import { rules } from '@/utils/rules'
import PrintOptionsFields from './PrintOptionsFields.vue'
import PrinterDiscovery from './PrinterDiscovery.vue'

const showDialog = defineModel<boolean>('show', { default: false })
const form = defineModel<PrinterCreateOrUpdateSchema>({ required: true })

withDefaults(
  defineProps<{
    title?: string
    submitLabel?: string
    loading?: boolean
  }>(),
  {
    title: 'Tiskárna',
    submitLabel: 'uložit',
    loading: false,
  },
)

const emit = defineEmits<{
  (e: 'submit', body: PrinterCreateOrUpdateSchema): void
}>()

// CUPS / IPP listens on 631, raw printing on 9100
const onProtocolChange = (protocol: string) => {
  if (protocol === 'ipp' && form.value.port === 9100) form.value.port = 631
  if (protocol === 'raw' && form.value.port === 631) form.value.port = 9100
}

const onDiscovered = (ip: string, port: number) => {
  form.value.ip = ip
  form.value.port = port
  if (!form.value.code) form.value.code = ip
}

const onSubmit = () => {
  emit('submit', {
    ...form.value,
    code: form.value.code.trim(),
    description: form.value.description?.trim() || null,
    // a cleared number input yields '' - the API wants it unset
    defaults: Object.fromEntries(
      Object.entries(form.value.defaults ?? {}).map(([key, value]) => [
        key,
        (value as unknown) === '' ? null : value,
      ]),
    ),
  })
}
</script>
