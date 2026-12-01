import { replayQueue, type ReplaySummary } from './replay'
import { REPLAY_SYNC_TAG } from './types'

const WAIT_LIMIT_MS = 90_000

interface SyncRegistration extends ServiceWorkerRegistration {
  sync?: { register(tag: string): Promise<void> }
}

/**
 * Asks the service worker to replay the queue in the background (Background Sync where the
 * browser has it, a message everywhere else). Without a controlling worker (dev server, first
 * load) the replay runs right here - same engine, guarded by a Web Lock.
 *
 * With `wait`, resolves with the outcome so the caller can report it.
 */
export async function requestReplay(wait = false): Promise<ReplaySummary | undefined> {
  const container = typeof navigator !== 'undefined' ? navigator.serviceWorker : undefined
  const registration = (await container?.getRegistration?.()) as SyncRegistration | undefined
  const worker = container?.controller ?? registration?.active

  if (!worker) return replayQueue()

  // the browser retries the sync by itself when the replay (in the worker) fails on the network
  await registration?.sync?.register(REPLAY_SYNC_TAG).catch(() => undefined)

  if (!wait) {
    worker.postMessage({ type: 'replay' })
    return undefined
  }
  return new Promise<ReplaySummary | undefined>((resolve) => {
    const channel = new MessageChannel()
    const timer = setTimeout(() => resolve(undefined), WAIT_LIMIT_MS)
    channel.port1.onmessage = (event: MessageEvent<ReplaySummary>) => {
      clearTimeout(timer)
      resolve(event.data)
    }
    worker.postMessage({ type: 'replay' }, [channel.port2])
  })
}
