/**
 * Service worker: keeps the app installable, caches the hashed build assets and - the important
 * part - replays the writes that failed on a bad network, off the main thread.
 */
import { replayQueue } from './offline/replay'
import { REPLAY_SYNC_TAG } from './offline/types'

// the app tsconfig uses the DOM lib - the worker scope is typed locally
interface WorkerScope {
  skipWaiting(): Promise<void>
  clients: { claim(): Promise<void> }
  addEventListener(type: string, listener: (event: never) => void): void
}
interface Extendable {
  waitUntil(promise: Promise<unknown>): void
}
interface SyncLikeEvent extends Extendable {
  tag: string
}
interface MessageLikeEvent extends Extendable {
  data?: { type?: string }
  ports: MessagePort[]
}
interface FetchLikeEvent {
  request: Request
  respondWith(response: Promise<Response>): void
}

const scope = self as unknown as WorkerScope
const STATIC_CACHE = 'static-assets'

// registerType: 'autoUpdate' - a new worker takes over right away
scope.addEventListener('install', () => void scope.skipWaiting())
scope.addEventListener('activate', (event: Extendable) => event.waitUntil(scope.clients.claim()))

// Hashed build output is immutable, safe to cache-first. Pages and the API are dynamic
// (auth, CSRF) and never served from a cache.
scope.addEventListener('fetch', (event: FetchLikeEvent) => {
  const { request } = event
  if (request.method !== 'GET' || new URL(request.url).pathname.startsWith('/static/') === false) {
    return
  }
  event.respondWith(
    caches.open(STATIC_CACHE).then(async (cache) => {
      const cached = await cache.match(request)
      if (cached) return cached
      const response = await fetch(request)
      if (response.ok) await cache.put(request, response.clone())
      return response
    }),
  )
})

// Background Sync: the browser fires it when connectivity is back and retries when we throw
scope.addEventListener('sync', (event: SyncLikeEvent) => {
  if (event.tag !== REPLAY_SYNC_TAG) return
  event.waitUntil(
    replayQueue().then((summary) => {
      if (summary.networkDown) throw new Error('network still down')
    }),
  )
})

scope.addEventListener('message', (event: MessageLikeEvent) => {
  if (event.data?.type !== 'replay') return
  const port = event.ports[0]
  event.waitUntil(
    replayQueue()
      .then((summary) => port?.postMessage(summary))
      .catch(() => port?.postMessage(undefined)),
  )
})
