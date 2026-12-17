<template>
  <ForegroundPanel no-padding class="overflow-hidden">
    <div class="relative grid h-full content-center gap-6 overflow-hidden px-6 py-4">
      <div class="absolute -right-12 -top-10 h-40 w-40 rounded-full bg-primary/10 blur-3xl" />
      <div class="absolute bottom-0 left-20 h-24 w-24 rounded-full bg-orange/10 blur-2xl" />

      <div class="relative flex flex-col gap-4">
        <div>
          <div class="text-xs font-semibold uppercase tracking-wide text-primary">
            Přehled skladu
          </div>
          <h1 class="mt-2 max-w-3xl text-3xl font-semibold leading-tight text-balance">
            Řízení zásob, objednávek a skladových pohybů na jednom místě.
          </h1>
          <p class="mt-2 max-w-2xl text-sm leading-6 text-gray-6">
            Sledujte hodnotu skladu, otevřené objednávky a aktivní příjemky nebo výdejky v jednom
            přehledu.
          </p>
        </div>

        <div class="flex flex-wrap gap-2">
          <q-btn
            color="primary"
            unelevated
            icon="sym_o_receipt_long"
            label="Objednávky"
            :to="{ name: 'orders' }"
          />
          <q-btn
            color="grey-8"
            flat
            icon="sym_o_package_2"
            label="Produkty"
            :to="{ name: 'products' }"
          />
          <q-btn
            color="primary"
            icon="sym_o_swap_horiz"
            label="Přesun zásob"
            flat
            unelevated
            @click="movementDialogOpen = true"
          />
        </div>
      </div>
    </div>
    <MovementDialog v-model="movementDialogOpen" />
  </ForegroundPanel>
</template>

<script setup lang="ts">
import ForegroundPanel from '@/components/ForegroundPanel.vue'
import MovementDialog from '@/components/movement/MovementDialog.vue'
import { ref } from 'vue'

const movementDialogOpen = ref(false)
</script>
