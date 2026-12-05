import { encodeApiRequestUrl, fetchWithEncodedPath } from '../utils/encode-api-path'
import { discardSent, listQueued, markQueued, recordSending } from './ledger'
import { isProtectedWrite, isTransientResponse } from './policy'
import { QUEUED_HEADER, IDEMPOTENCY_HEADER } from './types'

/** Tuned for a LAN: a healthy answer takes well under a second */
export const WRITE_TIMEOUT_MS = 10_000
export const WRITE_RETRY_DELAY_MS = 1_000
const MAX_ATTEMPTS = 2 // the request + one retry
const LARGE_BODY_BYTES = 512 * 1024
const LARGE_BODY_TIMEOUT_MS = 60_000

export interface ResilientFetchHooks {
  /** a write was parked in the ledger - tell the user and start the background replay */
  onQueued?: (info: { id: string; title: string }) => void
  /** a write went through - a good moment to replay what is waiting in the queue */
  onSuccess?: (info: { queuedWaiting: boolean }) => void
  sleep?: (ms: number) => Promise<void>
}

const hooks: ResilientFetchHooks = {}

export function configureResilientFetch(next: ResilientFetchHooks): void {
  Object.assign(hooks, next)
}

const defaultSleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms))

async function attempt(
  url: string,
  init: RequestInit,
  timeoutMs: number,
  callerSignal: AbortSignal | null,
): Promise<Response> {
  const controller = new AbortController()
  const abort = () => controller.abort()
  callerSignal?.addEventListener('abort', abort)
  const timer = setTimeout(abort, timeoutMs)
  try {
    return await fetch(url, { ...init, signal: controller.signal })
  } finally {
    clearTimeout(timer)
    callerSignal?.removeEventListener('abort', abort)
  }
}

function queuedResponse(id: string): Response {
  return new Response(
    JSON.stringify({
      success: true,
      queued: true,
      message: 'Změna čeká ve frontě na odeslání',
      data: null,
      error: null,
      queue_id: id,
    }),
    { status: 202, headers: { 'Content-Type': 'application/json', [QUEUED_HEADER]: '1' } },
  )
}

/**
 * `fetch` for the generated SDK. Reads are passed through. Every write is
 *  1. written to the ledger (write-ahead),
 *  2. sent with a timeout + one retry, always under the same `Idempotency-Key`,
 *  3. forgotten when it got through - or parked in the queue when the network failed, answering
 *     202 + `X-Queued`, so the worker can go on while the service worker replays it.
 */
export async function resilientFetch(
  input: RequestInfo | URL,
  init?: RequestInit,
): Promise<Response> {
  const sleep = hooks.sleep ?? defaultSleep
  const request = new Request(input, init)
  const url = new URL(request.url)

  if (!isProtectedWrite(request.method, url.pathname)) {
    return fetchWithEncodedPath(request)
  }

  const callerSignal = request.signal
  const body = request.body ? await request.clone().arrayBuffer() : null
  const id = crypto.randomUUID()
  const headers = new Headers(request.headers)
  headers.set(IDEMPOTENCY_HEADER, id)
  const finalUrl = encodeApiRequestUrl(url).href
  const requestInitWithKey: RequestInit = {
    ...requestInit(request, body),
    headers,
  }

  let ledgered = true
  try {
    await recordSending({
      id,
      method: request.method,
      url: finalUrl,
      headers: [...headers.entries()],
      body,
    })
  } catch (error) {
    // storage unavailable (private mode, quota): still do the request, just without the safety net
    console.warn('Write ledger unavailable', error)
    ledgered = false
  }

  const timeout =
    body && body.byteLength > LARGE_BODY_BYTES ? LARGE_BODY_TIMEOUT_MS : WRITE_TIMEOUT_MS
  let reason = 'síť'
  for (let n = 1; n <= MAX_ATTEMPTS; n++) {
    try {
      const response = await attempt(finalUrl, requestInitWithKey, timeout, callerSignal)
      if (!isTransientResponse(response)) {
        if (ledgered) await discardSent(id).catch(() => undefined)
        await notifySuccess()
        return response
      }
      reason = `Server odpověděl ${response.status}`
    } catch (error) {
      if (callerSignal.aborted) {
        // the caller gave up on purpose - not a connectivity problem
        if (ledgered) await discardSent(id).catch(() => undefined)
        throw error
      }
      reason =
        error instanceof Error && error.name === 'AbortError'
          ? 'Vypršel časový limit'
          : 'Síť není dostupná'
    }
    if (n < MAX_ATTEMPTS) await sleep(WRITE_RETRY_DELAY_MS)
  }

  if (!ledgered) {
    throw new TypeError('Požadavek se nepodařilo odeslat a nelze jej uložit do fronty')
  }
  const entry = await markQueued(id, reason)
  hooks.onQueued?.({ id, title: entry?.title ?? request.method })
  return queuedResponse(id)
}

async function notifySuccess(): Promise<void> {
  if (!hooks.onSuccess) return
  const waiting = (await listQueued().catch(() => [])).length > 0
  hooks.onSuccess({ queuedWaiting: waiting })
}

function requestInit(request: Request, body: ArrayBuffer | null): RequestInit {
  const hasBody = request.method !== 'GET' && request.method !== 'HEAD'
  return {
    method: request.method,
    headers: request.headers,
    body: hasBody ? body : undefined,
    credentials: request.credentials,
    signal: request.signal,
    redirect: request.redirect,
  }
}
