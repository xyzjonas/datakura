<template>
  <MobileHome v-if="scannerMode" />
  <div v-else class="relative flex-1 flex flex-col gap-3">
    <div class="flex flex-wrap items-center justify-end gap-2" data-testid="dashboard-toolbar">
      <template v-if="editing">
        <q-btn
          flat
          dense
          icon="sym_o_add"
          label="Přidat widget"
          color="primary"
          data-testid="add-widget"
          @click="pickerOpen = true"
        />
        <q-btn
          flat
          dense
          icon="sym_o_restart_alt"
          label="Výchozí rozložení"
          color="grey-8"
          :loading="busy"
          data-testid="reset-layout"
          @click="resetLayout"
        />
        <q-btn
          flat
          dense
          icon="close"
          label="Zrušit"
          color="grey-8"
          :disable="busy"
          data-testid="cancel-edit"
          @click="cancelEdit"
        />
        <q-btn
          unelevated
          dense
          class="px-3"
          icon="sym_o_check"
          label="Uložit"
          color="primary"
          :loading="busy"
          data-testid="save-layout"
          @click="saveLayout"
        />
      </template>
      <q-btn
        v-else
        flat
        dense
        icon="sym_o_edit"
        label="Upravit"
        color="grey-8"
        data-testid="edit-layout"
        size="10px"
        :disable="loading"
        @click="editing = true"
      />
    </div>

    <q-inner-loading :showing="loading" />

    <div
      v-if="!loading && !draft.length"
      class="py-16 text-center text-gray-5"
      data-testid="empty-dashboard"
    >
      Úvodní stránka je prázdná. Použijte „Upravit“ a přidejte widgety.
    </div>
    <DashboardGrid v-if="!loading" v-model:layout="draft" v-model:editing="editing" />

    <WidgetPickerDialog
      v-model="pickerOpen"
      :placed="draft.map((item) => item.key)"
      @select="addWidget"
    />
  </div>
</template>

<script setup lang="ts">
import MobileHome from '@/components/mobile/MobileHome.vue'
import DashboardGrid from '@/components/widgets/DashboardGrid.vue'
import {
  DASHBOARD_COLUMNS,
  getDashboardWidget,
  type DashboardLayoutItem,
} from '@/components/widgets/dashboard-widgets'
import WidgetPickerDialog from '@/components/widgets/WidgetPickerDialog.vue'
import { useAppSettings } from '@/composables/use-app-settings'
import { useDashboardLayout } from '@/composables/use-dashboard-layout'
import { useQuasar } from 'quasar'
import { onMounted, ref, watch } from 'vue'

const $q = useQuasar()
const { scannerMode } = useAppSettings()
const { layout, loading, load, save, reset } = useDashboardLayout()

const editing = ref(false)
const pickerOpen = ref(false)
const busy = ref(false)
// what the grid shows / edits; equals the stored layout while not editing
const draft = ref<DashboardLayoutItem[]>([])

const copy = (items: DashboardLayoutItem[]) => items.map((item) => ({ ...item }))

const notifyError = (message: string) => $q.notify({ type: 'negative', message })

onMounted(async () => {
  if (scannerMode.value) {
    return
  }
  try {
    await load()
  } catch {
    notifyError('Rozložení úvodní stránky se nepodařilo načíst')
  }
  draft.value = copy(layout.value)
})

watch(layout, (value) => {
  if (!editing.value) {
    draft.value = copy(value)
  }
})

const addWidget = (key: string) => {
  const widget = getDashboardWidget(key)
  if (!widget) {
    return
  }
  const bottom = Math.max(0, ...draft.value.map((item) => item.y + item.h))
  const { w, h } = widget.defaultSize
  draft.value = [...draft.value, { key, x: 0, y: bottom, w: Math.min(w, DASHBOARD_COLUMNS), h }]
}

const cancelEdit = () => {
  draft.value = copy(layout.value)
  editing.value = false
}

const saveLayout = async () => {
  busy.value = true
  try {
    if (await save(draft.value)) {
      draft.value = copy(layout.value)
      editing.value = false
    }
  } catch {
    notifyError('Rozložení se nepodařilo uložit')
  } finally {
    busy.value = false
  }
}

const resetLayout = async () => {
  busy.value = true
  try {
    if (await reset()) {
      draft.value = copy(layout.value)
      editing.value = false
    }
  } catch {
    notifyError('Rozložení se nepodařilo obnovit')
  } finally {
    busy.value = false
  }
}
</script>
