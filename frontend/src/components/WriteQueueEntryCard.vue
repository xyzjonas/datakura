<template>
  <q-card
    flat
    bordered
    :class="entry.status === 'failed' ? 'border-red-6 border-2' : ''"
    :data-testid="`write-queue-entry-${entry.status}`"
  >
    <q-card-section class="flex flex-col gap-2">
      <div class="flex items-start gap-2">
        <q-badge :color="statusColor" :label="statusLabel" class="shrink-0 mt-1" />
        <div class="font-bold min-w-0 break-words">{{ entry.title }}</div>
        <span class="ml-auto text-muted text-sm shrink-0">{{ formatTime(entry.createdAt) }}</span>
      </div>

      <div v-if="entry.failure" class="bg-red-1 text-red-9 rounded-md p-3">
        <div class="font-bold">Proč to selhalo</div>
        <div data-testid="write-queue-failure-message">{{ entry.failure.message }}</div>
        <div class="font-bold mt-2">Jak to opravit</div>
        <div>{{ entry.fixHint }}</div>
      </div>

      <div class="text-sm font-mono text-muted break-all">{{ entry.method }} {{ entry.path }}</div>

      <q-expansion-item dense label="Vstupy požadavku" header-class="px-0">
        <pre class="text-xs whitespace-pre-wrap break-all m-0">{{ inputs }}</pre>
      </q-expansion-item>

      <q-expansion-item dense label="Historie pokusů" header-class="px-0">
        <q-list dense>
          <q-item v-for="(event, i) in entry.events" :key="i" class="px-0">
            <q-item-section side class="text-xs font-mono">{{
              formatTime(event.at)
            }}</q-item-section>
            <q-item-section>
              {{ EVENT_LABELS[event.type] }}<span v-if="event.detail"> - {{ event.detail }}</span>
            </q-item-section>
          </q-item>
        </q-list>
      </q-expansion-item>

      <div v-if="entry.status === 'failed'" class="flex justify-end">
        <q-btn
          unelevated
          color="negative"
          label="Označit jako ručně opraveno"
          data-testid="write-queue-acknowledge"
          @click="$emit('acknowledge')"
        />
      </div>
    </q-card-section>
  </q-card>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { LedgerEntry, LedgerEventType } from '@/offline/types'
import { parseJsonBody } from '@/offline/describe'

const props = defineProps<{ entry: LedgerEntry }>()
defineEmits<{ acknowledge: [] }>()

const EVENT_LABELS: Record<LedgerEventType, string> = {
  queued: 'Zařazeno do fronty',
  recovered: 'Obnoveno',
  'replay-attempt': 'Pokus o odeslání',
  'network-failure': 'Síť selhala',
  replayed: 'Odesláno',
  rejected: 'Odmítnuto serverem',
  acknowledged: 'Potvrzeno uživatelem',
}

const STATUS: Record<LedgerEntry['status'], { label: string; color: string }> = {
  sending: { label: 'odesílá se', color: 'grey' },
  queued: { label: 'čeká', color: 'warning' },
  replayed: { label: 'odesláno', color: 'positive' },
  failed: { label: 'SELHALO', color: 'negative' },
  acknowledged: { label: 'opraveno ručně', color: 'grey-7' },
}

const statusLabel = computed(() => STATUS[props.entry.status].label)
const statusColor = computed(() => STATUS[props.entry.status].color)

const inputs = computed(() => {
  const json = parseJsonBody(props.entry.body)
  if (json) return JSON.stringify(json, null, 2)
  return props.entry.body?.byteLength
    ? `(binární / nestrukturovaná data, ${props.entry.body.byteLength} B)`
    : '(bez těla)'
})

const formatTime = (at: number) => new Date(at).toLocaleString('cs-CZ')
</script>
