<template>
  <q-card flat bordered class="rounded-md">
    <div class="p-4 flex flex-col gap-4">
      <div>
        <div class="text-caption text-muted">
          Vybraná tiskárna:
          <q-badge :color="currentPrinter?.code ? 'primary' : 'grey-8'">
            {{ currentPrinter?.code ?? 'nenastaveno' }}
          </q-badge>
        </div>
        <div class="text-sm text-muted mt-1">
          {{
            currentPrinter?.description ||
            'Vyberte tiskárnu, na kterou se mají tisky odesílat automaticky.'
          }}
        </div>
      </div>

      <PrinterSelect
        :key="selectKey"
        v-model="selectedCode"
        :printer-type="printerType"
        label="Přiřadit tiskárnu"
        hint="Lze vyhledat podle kódu nebo popisu"
      />

      <div class="flex flex-wrap gap-3">
        <q-btn
          unelevated
          color="primary"
          icon="add"
          label="nová tiskárna"
          @click="openCreateDialog"
        />
        <q-btn
          v-if="currentPrinter"
          outline
          color="negative"
          icon="delete"
          label="odebrat přiřazení"
          :loading="saving"
          @click="clear"
        />
        <q-btn
          flat
          color="primary"
          icon="save"
          label="nastavit jako výchozí"
          :loading="saving"
          :disable="!selectedCode || selectedCode === currentPrinter?.code"
          class="ml-auto"
          @click="save"
        />
      </div>
    </div>
  </q-card>

  <PrinterUpsertDialog
    v-model:show="showCreateDialog"
    v-model="printerForm"
    title="Přidat tiskárnu"
    submit-label="přidat"
    :loading="creating"
    @submit="createPrinter"
  />
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesAuthSetDefaultPrinter,
  warehouseApiRoutesPrintersCreatePrinter,
  type PrinterCreateOrUpdateSchema,
} from '@/client'
import PrinterSelect from '@/components/selects/PrinterSelect.vue'
import { useApi } from '@/composables/use-api'
import { useAuth } from '@/composables/use-auth'
import { useQuasar } from 'quasar'
import { computed, ref, watch } from 'vue'
import PrinterUpsertDialog from './PrinterUpsertDialog.vue'

const props = defineProps<{ printerType: 'zebra' | 'document' }>()

const { onResponse } = useApi()
const $q = useQuasar()
const { user, whoami } = useAuth()

const selectedCode = ref<string | null>(null)
const selectKey = ref(0)
const showCreateDialog = ref(false)
const saving = ref(false)
const creating = ref(false)

const emptyForm = (): PrinterCreateOrUpdateSchema => ({
  code: '',
  description: null,
  printer_type: props.printerType,
  defaults: {},
})
const printerForm = ref<PrinterCreateOrUpdateSchema>(emptyForm())

const currentPrinter = computed(() =>
  props.printerType === 'document'
    ? (user.value?.default_document_printer ?? null)
    : (user.value?.default_barcode_printer ?? null),
)

watch(
  currentPrinter,
  (printer) => {
    selectedCode.value = printer?.code ?? null
  },
  { immediate: true },
)

const openCreateDialog = () => {
  printerForm.value = emptyForm()
  showCreateDialog.value = true
}

const createPrinter = async (body: PrinterCreateOrUpdateSchema) => {
  creating.value = true
  try {
    const response = onResponse(await warehouseApiRoutesPrintersCreatePrinter({ body }))
    if (response?.data) {
      selectedCode.value = response.data.code
      selectKey.value += 1
      showCreateDialog.value = false
    }
  } finally {
    creating.value = false
  }
}

const save = async () => {
  saving.value = true
  try {
    const response = onResponse(
      await warehouseApiRoutesAuthSetDefaultPrinter({
        body: { printer_code: selectedCode.value, printer_type: props.printerType },
      }),
    )
    if (response) {
      await whoami()
      $q.notify({
        type: 'positive',
        message: selectedCode.value ? 'Výchozí tiskárna uložena' : 'Přiřazení tiskárny odebráno',
      })
    }
  } finally {
    saving.value = false
  }
}

const clear = async () => {
  selectedCode.value = null
  await save()
}
</script>
