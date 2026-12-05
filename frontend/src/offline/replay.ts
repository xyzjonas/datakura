import { extractFailureMessage } from './describe'
import {
  listQueued,
  markNetworkFailure,
  markRejected,
  markReplayAttempt,
  markReplayed,
  purgeExpired,
  recoverOrphans,
} from './ledger'
import { isTransientResponse } from './policy'
import type { LedgerEntry } from './types'

export const REPLAY_TIMEOUT_MS = 20_000
const MAX_BODY_CHARS = 4000
const LOCK_NAME = 'datakura-write-replay'

export interface ReplaySummary {
  /** `false` when another context is already replaying */
  ran: boolean
  replayed: number
  rejected: number
  /** the network is still down - the rest stays queued */
  networkDown: boolean
}

export interface ReplayOptions {
  fetchImpl?: typeof fetch
  now?: () => number
  timeoutMs?: number
}

async function send(
  entry: LedgerEntry,
  fetchImpl: typeof fetch,
  timeoutMs: number,
): Promise<Response> {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  try {
    return await fetchImpl(entry.url, {
      method: entry.method,
      headers: entry.headers,
      body: entry.body,
      credentials: 'same-origin',
      signal: controller.signal,
    })
  } finally {
    clearTimeout(timer)
  }
}

async function replayAll(options: ReplayOptions): Promise<ReplaySummary> {
  const { fetchImpl = fetch, now = Date.now, timeoutMs = REPLAY_TIMEOUT_MS } = options
  const summary: ReplaySummary = { ran: true, replayed: 0, rejected: 0, networkDown: false }

  await purgeExpired(now())
  await recoverOrphans(now())

  // strictly in the order the worker made them
  for (const entry of await listQueued()) {
    await markReplayAttempt(entry.id, now())
    let response: Response
    try {
      response = await send(entry, fetchImpl, timeoutMs)
    } catch (error) {
      await markNetworkFailure(entry.id, error instanceof Error ? error.message : 'síť', now())
      summary.networkDown = true
      break // no point in hammering a dead network, keeps the order
    }

    if (isTransientResponse(response)) {
      await markNetworkFailure(
        entry.id,
        `Server odpověděl ${response.status}, zkusíme později`,
        now(),
      )
      summary.networkDown = true
      break
    }

    if (response.ok) {
      const already = response.headers.get('Idempotent-Replayed') === 'true'
      await markReplayed(
        entry.id,
        already
          ? `Server už požadavek zpracoval dříve (${response.status})`
          : `Odesláno (${response.status})`,
        now(),
      )
      summary.replayed++
      continue
    }

    // the network was fine, the server said no => the change is NOT persisted
    const bodyText = (await response.text().catch(() => '')).slice(0, MAX_BODY_CHARS)
    await markRejected(entry.id, {
      at: now(),
      status: response.status,
      statusText: response.statusText,
      message: extractFailureMessage(response.status, response.statusText, bodyText),
      body: bodyText,
    })
    summary.rejected++
    // later writes are independent records - keep replaying them, each is judged on its own
  }
  return summary
}

/**
 * Replays the queued writes. Safe to call from the page AND the service worker at once: only
 * one context replays (Web Locks), and the idempotency key protects against double-applying.
 */
export async function replayQueue(options: ReplayOptions = {}): Promise<ReplaySummary> {
  const locks = typeof navigator !== 'undefined' ? navigator.locks : undefined
  if (!locks) return replayAll(options)
  const result = await locks.request(LOCK_NAME, { ifAvailable: true }, async (lock) =>
    lock ? replayAll(options) : undefined,
  )
  return result ?? { ran: false, replayed: 0, rejected: 0, networkDown: false }
}
