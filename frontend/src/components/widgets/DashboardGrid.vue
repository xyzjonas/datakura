<template>
  <div>
    <div
      :key="renderKey"
      ref="gridEl"
      class="grid-stack"
      :class="{ 'is-editing': editing }"
      data-testid="dashboard-grid"
    >
      <div
        v-for="item in items"
        :key="item.key"
        class="grid-stack-item"
        :gs-id="item.key"
        :gs-x="item.x"
        :gs-y="item.y"
        :gs-w="item.w"
        :gs-h="item.h"
        :data-testid="`grid-item-${item.key}`"
      >
        <div
          class="grid-stack-item-content rounded"
          :class="editing ? 'ring-1 ring-primary/50 cursor-move' : ''"
        >
          <template v-if="editing">
            <WidgetPreview :widget-key="item.key" class="h-full" />
            <q-btn
              round
              dense
              unelevated
              size="sm"
              color="negative"
              icon="close"
              class="absolute right-1 top-1 z-10"
              :data-testid="`remove-${item.key}`"
              @click="remove(item.key)"
            >
              <q-tooltip>Odebrat widget</q-tooltip>
            </q-btn>
          </template>
          <div v-else class="h-full [&>*]:h-full">
            <component :is="getDashboardWidget(item.key)?.component" />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { GridStack } from 'gridstack'
import 'gridstack/dist/gridstack.min.css'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  DASHBOARD_COLUMNS,
  getDashboardWidget,
  type DashboardLayoutItem,
} from './dashboard-widgets'
import WidgetPreview from './WidgetPreview.vue'

const CELL_HEIGHT = 80
const MOBILE_BREAKPOINT = 768

const layout = defineModel<DashboardLayoutItem[]>('layout', { required: true })
const editing = defineModel<boolean>('editing', { default: false })

const gridEl = ref<HTMLElement | null>(null)
const renderKey = ref(0)
let grid: GridStack | null = null

const serialize = (items: DashboardLayoutItem[]) =>
  JSON.stringify(items.map(({ key, x, y, w, h }) => [key, x, y, w, h]))
// what the grid itself last wrote to the model - anything else is an outside change
let lastSynced = serialize(layout.value)

// widgets unknown to this client version are never rendered
const items = computed(() => layout.value.filter((item) => getDashboardWidget(item.key)))

const syncFromGrid = () => {
  // in the 1-column (mobile) mode the positions are not the stored desktop ones
  if (!grid || grid.getColumn() !== DASHBOARD_COLUMNS) {
    return
  }
  const next = grid.getGridItems().flatMap((el) => {
    const node = el.gridstackNode
    return node
      ? [{ key: String(node.id), x: node.x ?? 0, y: node.y ?? 0, w: node.w ?? 1, h: node.h ?? 1 }]
      : []
  })
  lastSynced = serialize(next)
  layout.value = next
}

const initGrid = () => {
  if (!gridEl.value) {
    return
  }
  const instance = GridStack.init(
    {
      column: DASHBOARD_COLUMNS,
      cellHeight: CELL_HEIGHT,
      margin: 8,
      animate: true,
      staticGrid: !editing.value,
      columnOpts: { breakpoints: [{ w: MOBILE_BREAKPOINT, c: 1 }] },
    },
    gridEl.value,
  )
  if (!instance) {
    return
  }
  grid = instance
  instance.on('change', syncFromGrid)
  // gridstack may have resolved overlaps / gravity
  syncFromGrid()
}

const destroyGrid = () => {
  grid?.destroy(false)
  grid = null
}

const rebuild = async () => {
  destroyGrid()
  renderKey.value++
  await nextTick()
  initGrid()
}

const remove = (key: string) => {
  layout.value = layout.value.filter((item) => item.key !== key)
}

onMounted(initGrid)
onBeforeUnmount(destroyGrid)

watch(layout, (value) => {
  if (serialize(value) !== lastSynced) {
    lastSynced = serialize(value)
    void rebuild()
  }
})
watch(editing, (value) => grid?.setStatic(!value))
</script>
