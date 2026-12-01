<template>
  <q-card flat bordered class="rounded-md">
    <div class="p-4 flex flex-col gap-5">
      <p class="text-sm text-muted max-w-3xl">
        Vyberte, které ukazatele se zobrazí v sekci „Klíčové ukazatele skladu“ na úvodní stránce, a
        kolik jich může být vedle sebe. Nastavení platí pro tento prohlížeč.
      </p>

      <div class="grid gap-6 lg:grid-cols-2">
        <div class="flex flex-col gap-4">
          <div>
            <div class="text-xs font-semibold uppercase tracking-wide text-gray-5 mb-1">
              Zobrazené ukazatele
            </div>
            <q-list separator class="rounded border dark:border-dark-3 overflow-hidden">
              <q-item v-for="widget in DASHBOARD_WIDGETS" :key="widget.key" tag="label" dense>
                <q-item-section side>
                  <q-checkbox
                    v-model="widgetKeys"
                    :val="widget.key"
                    :data-testid="`dashboard-widget-${widget.key}`"
                  />
                </q-item-section>
                <q-item-section avatar>
                  <q-icon :name="widget.icon" />
                </q-item-section>
                <q-item-section>
                  <q-item-label>{{ widget.label }}</q-item-label>
                  <q-item-label caption>{{ widget.description }}</q-item-label>
                </q-item-section>
              </q-item>
            </q-list>
          </div>

          <div>
            <div class="text-xs font-semibold uppercase tracking-wide text-gray-5 mb-1">
              Počet sloupců
            </div>
            <q-btn-toggle
              v-model="columns"
              :options="columnOptions"
              unelevated
              toggle-color="primary"
              color="grey-3"
              text-color="grey-8"
              data-testid="dashboard-columns"
            />
          </div>

          <div>
            <q-btn flat dense color="primary" label="Obnovit výchozí" @click="reset" />
          </div>
        </div>

        <div>
          <div class="text-xs font-semibold uppercase tracking-wide text-gray-5 mb-1">Náhled</div>
          <div class="rounded border border-dashed dark:border-dark-3 p-3">
            <WidgetGrid v-if="widgets.length" :columns="columns" data-testid="dashboard-preview">
              <div
                v-for="widget in widgets"
                :key="widget.key"
                class="flex h-20 flex-col items-center justify-center gap-1 rounded bg-primary/10 px-2 text-center text-xs font-semibold text-primary"
                data-testid="dashboard-preview-tile"
              >
                <q-icon :name="widget.icon" size="sm" />
                {{ widget.label }}
              </div>
            </WidgetGrid>
            <div v-else class="py-6 text-center text-sm text-muted">
              Žádný ukazatel není vybrán – sekce se na úvodní stránce nezobrazí.
            </div>
          </div>
        </div>
      </div>
    </div>
  </q-card>
</template>

<script setup lang="ts">
import { DASHBOARD_WIDGETS } from '@/components/widgets/dashboard-widgets'
import WidgetGrid from '@/components/widgets/WidgetGrid.vue'
import {
  DASHBOARD_MAX_COLUMNS,
  DASHBOARD_MIN_COLUMNS,
  useDashboardLayout,
} from '@/composables/use-dashboard-layout'

const { widgetKeys, widgets, columns, reset } = useDashboardLayout()

const columnOptions = Array.from(
  { length: DASHBOARD_MAX_COLUMNS - DASHBOARD_MIN_COLUMNS + 1 },
  (_, index) => {
    const value = DASHBOARD_MIN_COLUMNS + index
    return { label: String(value), value }
  },
)
</script>
