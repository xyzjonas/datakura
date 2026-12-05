<template>
  <div>
    <!-- CRITICAL: a replayed write was rejected by the server, a human has to fix it -->
    <q-banner
      v-if="failed.length"
      dense
      class="bg-red-8 text-white py-3"
      data-testid="write-queue-critical-banner"
    >
      <template #avatar>
        <q-icon name="sym_o_error" size="lg" />
      </template>
      <div class="font-bold text-lg">
        KRITICKÁ CHYBA: {{ failed.length }}
        {{ failed.length === 1 ? 'změna nebyla uložena' : 'změn nebylo uloženo' }}
      </div>
      <div>
        Server odmítl zpožděný požadavek. Data v systému nesouhlasí se skutečností a je nutné je
        opravit ručně.
      </div>
      <template #action>
        <q-btn
          flat
          unelevated
          class="bg-white text-red-8 font-bold"
          label="Zobrazit a opravit"
          :to="{ name: 'writeQueue' }"
          data-testid="write-queue-critical-link"
        />
      </template>
    </q-banner>

    <q-banner
      v-else-if="pending.length"
      dense
      class="bg-amber-8 text-black"
      data-testid="write-queue-pending-banner"
    >
      <template #avatar>
        <q-icon name="sym_o_cloud_off" />
      </template>
      {{ pending.length }} {{ pending.length === 1 ? 'změna čeká' : 'změn čeká' }} na odeslání
      (zatím nejsou uloženy na serveru).
      <template #action>
        <q-btn flat dense label="Detail" :to="{ name: 'writeQueue' }" />
        <q-btn
          flat
          dense
          label="Odeslat nyní"
          :loading="replaying"
          data-testid="write-queue-replay"
          @click="replayNow"
        />
      </template>
    </q-banner>
  </div>
</template>

<script setup lang="ts">
import { useWriteQueue } from '@/composables/use-write-queue'

const { pending, failed, replaying, replayNow } = useWriteQueue()
</script>
