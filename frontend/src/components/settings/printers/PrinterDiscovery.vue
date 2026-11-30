<template>
  <div class="flex flex-col gap-2">
    <q-btn
      outline
      color="primary"
      icon="sym_o_radar"
      label="najít tiskárny v síti"
      :loading="scanning"
      @click="scan"
    />
    <q-list v-if="found !== null" bordered separator class="rounded">
      <q-item v-if="!found.length">
        <q-item-section class="text-muted">V síti nebyla nalezena žádná tiskárna.</q-item-section>
      </q-item>
      <q-item
        v-for="item in found"
        :key="item.ip"
        clickable
        :disable="item.configured"
        @click="emit('select', item.ip, item.port)"
      >
        <q-item-section>{{ item.ip }}:{{ item.port }}</q-item-section>
        <q-item-section v-if="item.configured" side>
          <q-badge color="grey-7">již nastaveno</q-badge>
        </q-item-section>
      </q-item>
    </q-list>
  </div>
</template>

<script setup lang="ts">
import { warehouseApiRoutesPrintersDiscoverPrinters, type DiscoveredPrinterSchema } from '@/client'
import { useApi } from '@/composables/use-api'
import { ref } from 'vue'

const emit = defineEmits<{ (e: 'select', ip: string, port: number): void }>()

const { onResponse } = useApi()
const scanning = ref(false)
const found = ref<DiscoveredPrinterSchema[] | null>(null)

const scan = async () => {
  scanning.value = true
  try {
    const response = onResponse(await warehouseApiRoutesPrintersDiscoverPrinters())
    if (response) found.value = response.data
  } finally {
    scanning.value = false
  }
}
</script>
