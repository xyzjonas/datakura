import { computed, ref } from 'vue'
import { Notify } from 'quasar'
import {
  acknowledge as acknowledgeEntry,
  listEntries,
  purgeExpired,
  recoverOrphans,
  subscribeLedgerChanges,
} from '@/offline/ledger'
import { configureResilientFetch } from '@/offline/resilient-fetch'
import { requestReplay } from '@/offline/replay-trigger'
import type { LedgerEntry } from '@/offline/types'

const REPLAY_INTERVAL_MS = 30_000

const entries = ref<LedgerEntry[]>([])
const replaying = ref(false)
let started = false

async function refresh() {
  try {
    entries.value = (await listEntries()).reverse() // newest first
  } catch {
    entries.value = [] // IndexedDB unavailable - nothing to show
  }
}

async function replayNow(): Promise<void> {
  if (replaying.value) return
  replaying.value = true
  try {
    const summary = await requestReplay(true)
    if (!summary || !summary.ran) return
    if (summary.rejected > 0) {
      Notify.create({
        type: 'negative',
        message: `${summary.rejected} ze zpožděných změn server odmítl`,
        caption: 'Otevřete frontu změn a opravte je ručně',
        timeout: 8000,
      })
    } else if (summary.replayed > 0) {
      Notify.create({
        type: 'positive',
        message: `Odesláno ${summary.replayed} zpožděných změn`,
      })
    } else if (summary.networkDown) {
      Notify.create({ type: 'warning', message: 'Server stále není dostupný, zkusíme to znovu' })
    }
  } finally {
    replaying.value = false
    await refresh()
  }
}

/** Wires the ledger to the UI - call once at app start */
function start() {
  if (started) return
  started = true

  configureResilientFetch({
    onQueued: ({ title }) => {
      Notify.create({
        type: 'warning',
        icon: 'sym_o_cloud_off',
        message: 'Změna se nepodařila odeslat, je uložená ve frontě',
        caption: `${title}. Odešleme ji na pozadí, pracujte dál.`,
        timeout: 7000,
      })
      void requestReplay()
    },
    onSuccess: ({ queuedWaiting }) => {
      // the network works again - drain what is waiting, without bothering the user
      if (queuedWaiting) void requestReplay()
    },
  })

  subscribeLedgerChanges(() => void refresh())
  void (async () => {
    await purgeExpired().catch(() => undefined)
    await recoverOrphans().catch(() => undefined)
    await refresh()
    if (entries.value.some((e) => e.status === 'queued')) void requestReplay()
  })()

  window.addEventListener('online', () => void requestReplay())
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') void refresh()
  })
  // the service worker can't keep timers alive, so the page nudges it while something is waiting
  setInterval(() => {
    if (entries.value.some((e) => e.status === 'queued')) void requestReplay()
  }, REPLAY_INTERVAL_MS)
  // unsent changes only live in this browser - don't close the tab on them silently
  window.addEventListener('beforeunload', (event) => {
    if (entries.value.some((e) => e.status === 'queued' || e.status === 'sending')) {
      event.preventDefault()
    }
  })
}

export const useWriteQueue = () => {
  start()

  /** waiting for the network (or being sent right now) */
  const pending = computed(() => entries.value.filter((e) => e.status === 'queued'))
  /** CRITICAL: the server rejected them on replay, not yet acknowledged */
  const failed = computed(() => entries.value.filter((e) => e.status === 'failed'))
  /** everything that is over (replayed / acknowledged), kept 24 h */
  const history = computed(() =>
    entries.value.filter((e) => e.status === 'replayed' || e.status === 'acknowledged'),
  )

  const subjectState = (subject: string): 'queued' | 'failed' | undefined => {
    if (failed.value.some((e) => e.subjects.includes(subject))) return 'failed'
    if (pending.value.some((e) => e.subjects.includes(subject))) return 'queued'
    return undefined
  }

  const acknowledge = async (id: string) => {
    await acknowledgeEntry(id)
    await refresh()
  }

  return { entries, pending, failed, history, replaying, subjectState, replayNow, acknowledge }
}
