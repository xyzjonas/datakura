<template>
  <q-dialog v-model="open">
    <q-card class="w-[56rem] max-w-[95vw]">
      <q-card-section class="flex items-center">
        <div class="text-lg font-semibold">Přidat widget</div>
        <q-space />
        <q-btn icon="close" flat round dense v-close-popup />
      </q-card-section>

      <q-card-section class="grid max-h-[70vh] gap-3 overflow-auto sm:grid-cols-2">
        <button
          v-for="widget in DASHBOARD_WIDGETS"
          :key="widget.key"
          type="button"
          class="flex flex-col gap-2 rounded border p-3 text-left transition dark:border-dark-3"
          :class="
            isDisabled(widget)
              ? 'cursor-not-allowed opacity-50'
              : 'cursor-pointer hover:border-primary hover:bg-primary/5'
          "
          :disabled="isDisabled(widget)"
          :data-testid="`pick-${widget.key}`"
          @click="select(widget.key)"
        >
          <div class="flex items-center gap-2">
            <q-icon :name="widget.icon" size="22px" class="text-primary" />
            <span class="font-semibold">{{ widget.label }}</span>
            <q-badge v-if="isDisabled(widget)" color="grey-6" class="ml-auto" label="Již přidáno" />
          </div>
          <div class="text-xs text-gray-6">{{ widget.description }}</div>
          <WidgetPreview :widget-key="widget.key" class="h-24" />
        </button>
      </q-card-section>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import { DASHBOARD_WIDGETS, type DashboardWidgetDefinition } from './dashboard-widgets'
import WidgetPreview from './WidgetPreview.vue'

const props = defineProps<{
  /** keys of the widgets already on the grid */
  placed: string[]
}>()
const emit = defineEmits<{ select: [key: string] }>()
const open = defineModel<boolean>({ default: false })

const isDisabled = (widget: DashboardWidgetDefinition) =>
  widget.unique && props.placed.includes(widget.key)

const select = (key: string) => {
  emit('select', key)
  open.value = false
}
</script>
