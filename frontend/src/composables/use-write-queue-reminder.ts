import { Dialog } from 'quasar'
import { watch } from 'vue'
import { useRouter } from 'vue-router'
import { useWriteQueue } from './use-write-queue'

/** Routes the worker lands on after finishing a putaway / picking job */
const FINISH_ROUTES = new Set([
  'home',
  'warehouseInboundOrders',
  'warehouseOutboundOrders',
  'warehouseTransfer',
])
const REMIND_EVERY_MS = 3 * 60 * 1000

/**
 * When the worker wraps up (back at the dashboard / order list) and changes are still queued,
 * remind them that those are NOT on the server yet and offer a manual replay.
 */
export function useWriteQueueReminder() {
  const router = useRouter()
  const { pending, replayNow } = useWriteQueue()
  let lastReminder = 0
  let open = false

  const remind = () => {
    if (open || !pending.value.length || Date.now() - lastReminder < REMIND_EVERY_MS) return
    lastReminder = Date.now()
    open = true
    Dialog.create({
      title: 'Neodeslané změny',
      message: `${pending.value.length} změn čeká ve frontě a zatím NENÍ uloženo na serveru. Odeslat je nyní?`,
      ok: { label: 'Odeslat nyní', unelevated: true, color: 'primary' },
      cancel: { label: 'Později', flat: true },
    })
      .onOk(() => void replayNow())
      .onDismiss(() => (open = false))
  }

  router.afterEach((to) => {
    if (FINISH_ROUTES.has(String(to.name))) remind()
  })
  // the queue may become non-empty only after the worker already navigated away
  watch(
    () => pending.value.length,
    (count, before) => {
      if (count > before && FINISH_ROUTES.has(String(router.currentRoute.value.name))) remind()
    },
  )
}
