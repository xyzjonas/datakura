<template>
  <div class="rounded border p-2 flex flex-col gap-2" data-test="itinerary-bar">
    <div class="grid grid-cols-2 gap-2">
      <q-btn
        v-if="editable"
        outline
        no-caps
        color="primary"
        icon="sym_o_route"
        label="Přepočítat"
        class="touch-btn"
        :loading="reoptimizing"
        data-test="reoptimize"
        @click="reoptimize"
      />
      <q-btn
        outline
        no-caps
        color="primary"
        :icon="sort === 'location' ? 'sym_o_pin_drop' : 'sym_o_format_list_numbered'"
        :label="sort === 'location' ? 'Podle místa' : 'Podle řádku'"
        class="touch-btn"
        data-test="toggle-sort"
        @click="sort = sort === 'location' ? 'line' : 'location'"
      />
    </div>
    <div class="grid grid-cols-2 gap-2">
      <q-btn
        :outline="!hideUnavailable"
        :color="hideUnavailable ? 'negative' : 'grey-7'"
        :icon="hideUnavailable ? 'sym_o_visibility_off' : 'sym_o_visibility'"
        :label="`Nedostupné (${unavailable.length})`"
        :disable="unavailable.length === 0"
        no-caps
        class="touch-btn"
        data-test="toggle-unavailable"
        @click="hideUnavailable = !hideUnavailable"
      />
      <q-btn
        v-if="editable"
        outline
        no-caps
        color="negative"
        icon="sym_o_move_down"
        label="Přesunout nedostupné"
        class="touch-btn"
        :disable="unavailable.length === 0"
        :loading="offloading"
        data-test="move-unavailable"
        @click="confirm = true"
      />
    </div>

    <q-dialog v-model="confirm">
      <q-card class="w-full">
        <q-card-section>
          <div class="text-lg font-bold">Přesunout nedostupné položky?</div>
          <div class="text-sm text-muted mt-1">
            {{ unavailable.length }} nedostupných řádků se přesune do podřízené výdejky.
          </div>
        </q-card-section>
        <q-card-actions align="right">
          <q-btn v-close-popup flat no-caps label="Zrušit" data-test="move-cancel" />
          <q-btn
            v-close-popup
            unelevated
            no-caps
            color="negative"
            label="Přesunout"
            data-test="move-confirm"
            @click="offloadUnavailable"
          />
        </q-card-actions>
      </q-card>
    </q-dialog>
  </div>
</template>

<script setup lang="ts">
import type { OutboundWarehouseOrderSchema } from '@/client'
import { usePickingItinerary } from '@/composables/use-picking-itinerary'
import type { ItinerarySort } from '@/utils/picking-itinerary'
import { ref } from 'vue'

/** Handheld picking itinerary controls: re-plan, sort, hide / move unavailable rows. */
const order = defineModel<OutboundWarehouseOrderSchema>('order', { required: true })
const sort = defineModel<ItinerarySort>('sort', { required: true })
const hideUnavailable = defineModel<boolean>('hideUnavailable', { required: true })

const { editable, unavailable, reoptimizing, reoptimize, offloading, offloadUnavailable } =
  usePickingItinerary(order)

const confirm = ref(false)
</script>
