<template>
  <section class="flex flex-col gap-3">
    <h2 class="text-lg font-semibold uppercase text-negative">Vyčistit sklad</h2>
    <p class="text-muted max-w-3xl">
      Nenávratně smaže všechny skladové položky vybraného skladu včetně jejich pohybů a šarží, které
      už nikde jinde nejsou. Skladová místa zůstanou zachována. Akce se zaznamená do auditu.
    </p>

    <div class="flex items-center gap-4">
      <q-select
        v-model="warehouseId"
        :options="options"
        emit-value
        map-options
        outlined
        dense
        label="Sklad"
        class="w-72"
        data-test="purge-warehouse"
        :disable="running"
      />
      <q-btn
        color="negative"
        unelevated
        icon="sym_o_delete_forever"
        label="vyčistit sklad"
        data-test="purge-start"
        :loading="running"
        :disable="running || warehouseId === null"
        @click="confirming = true"
      />
      <q-btn
        v-if="status"
        flat
        dense
        :label="running ? 'přestat sledovat' : 'skrýt výsledek'"
        :data-test="running ? 'purge-stop' : 'purge-dismiss'"
        @click="dismiss"
      />
    </div>

    <PurgeConfirmDialog
      v-if="selected"
      v-model="confirming"
      :warehouse-name="selected.name"
      @confirm="start(selected.id, selected.name)"
    />

    <q-card v-if="status" flat bordered class="rounded-md">
      <div class="p-4 flex flex-col gap-3">
        <template v-if="status.state === 'pending'">
          <q-linear-progress indeterminate rounded size="10px" />
          <span class="text-muted text-sm" data-test="purge-progress">
            Úloha čeká ve frontě na zpracování...
          </span>
        </template>

        <template v-else-if="status.state === 'running'">
          <q-linear-progress :value="(status.percent ?? 0) / 100" rounded size="10px" />
          <div class="flex items-center gap-3 text-sm" data-test="purge-progress">
            <strong>{{ (status.percent ?? 0).toFixed(1) }} %</strong>
            <span class="text-muted">
              smazáno {{ status.stage_done }} z {{ status.stage_total }} položek
            </span>
          </div>
        </template>

        <q-banner
          v-else-if="status.state === 'failed'"
          rounded
          class="bg-negative/15"
          data-test="purge-error"
        >
          {{ status.error }}
        </q-banner>

        <div v-else-if="status.result" class="text-sm" data-test="purge-result">
          Smazáno: {{ status.result.items_deleted }} položek,
          {{ status.result.movements_deleted }} pohybů, {{ status.result.batches_deleted }} šarží.
        </div>
      </div>
    </q-card>
  </section>
</template>

<script setup lang="ts">
import { warehouseApiRoutesWarehouseGetWarehouses } from '@/client'
import { useApi } from '@/composables/use-api'
import { useWarehousePurgeJob } from '@/composables/use-warehouse-purge-job'
import { computed, ref } from 'vue'
import PurgeConfirmDialog from './PurgeConfirmDialog.vue'

const { onResponse } = useApi()
const { status, running, start, dismiss } = useWarehousePurgeJob()

const warehouses = ref<{ id: number; name: string }[]>([])
const warehouseId = ref<number | null>(null)
const confirming = ref(false)

const options = computed(() => warehouses.value.map((w) => ({ label: w.name, value: w.id })))
const selected = computed(() => warehouses.value.find((w) => w.id === warehouseId.value))

const response = await warehouseApiRoutesWarehouseGetWarehouses()
const data = onResponse(response)
warehouses.value = (data?.data ?? []).map((w) => ({ id: w.id, name: w.name }))
</script>
