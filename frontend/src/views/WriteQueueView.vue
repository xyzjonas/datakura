<template>
  <div class="flex flex-col flex-1 gap-4 max-w-4xl">
    <div class="flex items-center gap-3">
      <h1 class="text-lg m-0">FRONTA ZMĚN (DIAGNOSTIKA)</h1>
      <q-space />
      <q-toggle v-model="showHistory" label="Historie za 24 h" data-testid="write-queue-history" />
      <q-btn
        unelevated
        color="primary"
        icon="sym_o_sync"
        label="Odeslat nyní"
        :disable="!pending.length"
        :loading="replaying"
        data-testid="write-queue-replay-all"
        @click="replayNow"
      />
    </div>

    <p class="text-muted text-sm m-0">
      Změny, které se nepodařilo odeslat kvůli síti, čekají tady (jen v tomto zařízení) a odesílají
      se na pozadí. Hotová historie se po 24 hodinách maže, nevyřízené změny nikdy.
    </p>

    <section v-if="failed.length" class="flex flex-col gap-2">
      <h2 class="text-base text-negative m-0">
        Selhalo - vyžaduje ruční opravu ({{ failed.length }})
      </h2>
      <WriteQueueEntryCard
        v-for="entry in failed"
        :key="entry.id"
        :entry="entry"
        @acknowledge="confirmAcknowledge(entry)"
      />
    </section>

    <section class="flex flex-col gap-2">
      <h2 class="text-base m-0">Čeká na odeslání ({{ pending.length }})</h2>
      <EmptyPanel v-if="!pending.length" text="Žádné čekající změny" />
      <WriteQueueEntryCard v-for="entry in pending" :key="entry.id" :entry="entry" />
    </section>

    <section v-if="showHistory" class="flex flex-col gap-2">
      <h2 class="text-base m-0">Historie ({{ history.length }})</h2>
      <EmptyPanel v-if="!history.length" text="Za posledních 24 hodin nic" />
      <WriteQueueEntryCard v-for="entry in history" :key="entry.id" :entry="entry" />
    </section>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { Dialog } from 'quasar'
import EmptyPanel from '@/components/EmptyPanel.vue'
import WriteQueueEntryCard from '@/components/WriteQueueEntryCard.vue'
import { useWriteQueue } from '@/composables/use-write-queue'
import type { LedgerEntry } from '@/offline/types'

const { pending, failed, history, replaying, replayNow, acknowledge } = useWriteQueue()
const showHistory = ref(false)

const confirmAcknowledge = (entry: LedgerEntry) => {
  Dialog.create({
    title: 'Potvrdit ruční opravu',
    message: `Opravdu jste změnu „${entry.title}“ provedli ručně? Upozornění zmizí a nepůjde vrátit.`,
    ok: { label: 'Ano, opraveno', color: 'negative', unelevated: true },
    cancel: { label: 'Zrušit', flat: true },
    persistent: true,
  }).onOk(() => void acknowledge(entry.id))
}
</script>
