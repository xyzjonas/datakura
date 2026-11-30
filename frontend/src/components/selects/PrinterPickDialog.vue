<template>
  <q-dialog ref="dialogRef" @hide="onDialogHide">
    <q-card class="w-[28rem] max-w-full">
      <div class="p-4 flex flex-col gap-3">
        <div class="flex items-center">
          <span class="text-xl uppercase">Vyberte tiskárnu</span>
          <q-btn flat round icon="close" class="ml-auto" @click="onDialogCancel" />
        </div>

        <q-banner rounded class="bg-amber-1 text-amber-10">
          <template #avatar><q-icon name="sym_o_info" /></template>
          Nemáte nastavenou výchozí tiskárnu. Nastavíte ji v
          <strong>Nastavení → Přizpůsobení aplikace → Výchozí tiskárna</strong>
          , poté se tisk bude odesílat automaticky.
        </q-banner>

        <PrinterSelect v-model="code" :printer-type="printerType" />

        <div class="flex justify-end">
          <q-btn
            unelevated
            color="primary"
            icon="sym_o_print"
            label="vytisknout"
            :disable="!code"
            @click="onDialogOK(code)"
          />
        </div>
      </div>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import type { PrinterSchema } from '@/client'
import PrinterSelect from '@/components/selects/PrinterSelect.vue'
import { useDialogPluginComponent } from 'quasar'
import { ref } from 'vue'

defineProps<{ printerType: PrinterSchema['printer_type'] }>()
defineEmits([...useDialogPluginComponent.emits])

const { dialogRef, onDialogHide, onDialogOK, onDialogCancel } = useDialogPluginComponent()
const code = ref<string | null>(null)
</script>
