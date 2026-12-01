import { dbDelete, dbGet, dbGetAll, dbPut } from './ledger-db'
import { describeWrite, decodeApiPath, parseJsonBody } from './describe'
import {
  HISTORY_RETENTION_MS,
  type LedgerEntry,
  type LedgerEventType,
  type LedgerFailure,
} from './types'

/** `sending` entries older than this lost their page (crash / closed tab) - replay them */
export const ORPHAN_AFTER_MS = 2 * 60 * 1000
const MAX_EVENTS = 60

const CHANNEL = 'datakura-write-ledger'
const listeners = new Set<() => void>()
let channel: BroadcastChannel | undefined

function getChannel(): BroadcastChannel | undefined {
  if (typeof BroadcastChannel === 'undefined') return undefined
  if (!channel) {
    channel = new BroadcastChannel(CHANNEL)
    channel.onmessage = () => listeners.forEach((cb) => cb())
  }
  return channel
}

/** Calls `cb` whenever the ledger changes - in this context, another tab or the service worker */
export function subscribeLedgerChanges(cb: () => void): () => void {
  listeners.add(cb)
  getChannel()
  return () => listeners.delete(cb)
}

function notifyChanged(): void {
  listeners.forEach((cb) => cb())
  getChannel()?.postMessage('changed')
}

function addEvent(entry: LedgerEntry, type: LedgerEventType, detail?: string, at = Date.now()) {
  if (entry.events.length >= MAX_EVENTS) entry.events.splice(1, 1) // keep the first, drop the oldest
  entry.events.push({ at, type, detail })
}

async function update(
  id: string,
  mutate: (entry: LedgerEntry) => void,
): Promise<LedgerEntry | undefined> {
  const entry = await dbGet(id)
  if (!entry) return undefined
  mutate(entry)
  await dbPut(entry)
  notifyChanged()
  return entry
}

export interface NewWrite {
  id: string
  method: string
  url: string
  headers: [string, string][]
  body: ArrayBuffer | null
}

/** Write-ahead: persist the intent BEFORE the request leaves, so nothing is lost if the page dies */
export async function recordSending(write: NewWrite, now = Date.now()): Promise<LedgerEntry> {
  const path = decodeApiPath(new URL(write.url, 'http://local').pathname)
  const query = new URL(write.url, 'http://local').search
  const description = describeWrite(write.method, path, parseJsonBody(write.body))
  const entry: LedgerEntry = {
    ...write,
    createdAt: now,
    path: path + query,
    ...description,
    status: 'sending',
    attempts: 1,
    events: [],
  }
  await dbPut(entry)
  return entry
}

/** The request went through on the first line (no queue needed) - forget it */
export async function discardSent(id: string): Promise<void> {
  await dbDelete(id)
}

export async function markQueued(id: string, reason: string, now = Date.now()) {
  return update(id, (entry) => {
    entry.status = 'queued'
    addEvent(entry, 'queued', reason, now)
  })
}

export async function markReplayAttempt(id: string, now = Date.now()) {
  return update(id, (entry) => {
    entry.attempts += 1
    addEvent(entry, 'replay-attempt', undefined, now)
  })
}

export async function markNetworkFailure(id: string, reason: string, now = Date.now()) {
  return update(id, (entry) => addEvent(entry, 'network-failure', reason, now))
}

export async function markReplayed(id: string, detail: string, now = Date.now()) {
  return update(id, (entry) => {
    entry.status = 'replayed'
    entry.resolvedAt = now
    addEvent(entry, 'replayed', detail, now)
  })
}

/** CRITICAL - the server got the request and refused it, so the change was not persisted */
export async function markRejected(id: string, failure: LedgerFailure) {
  return update(id, (entry) => {
    entry.status = 'failed'
    entry.failure = failure
    addEvent(entry, 'rejected', failure.message, failure.at)
  })
}

export async function acknowledge(id: string, now = Date.now()) {
  return update(id, (entry) => {
    if (entry.status !== 'failed') return
    entry.status = 'acknowledged'
    entry.resolvedAt = now
    addEvent(entry, 'acknowledged', 'Označeno jako ručně opravené', now)
  })
}

export async function listEntries(): Promise<LedgerEntry[]> {
  return (await dbGetAll()).sort((a, b) => a.createdAt - b.createdAt)
}

/** Queued writes in the order they were made (the replay keeps that order) */
export async function listQueued(): Promise<LedgerEntry[]> {
  return (await listEntries()).filter((entry) => entry.status === 'queued')
}

/** `sending` entries whose page is gone become `queued` - the idempotency key makes that safe */
export async function recoverOrphans(now = Date.now()): Promise<number> {
  const orphans = (await listEntries()).filter(
    (entry) => entry.status === 'sending' && now - entry.createdAt > ORPHAN_AFTER_MS,
  )
  for (const orphan of orphans) {
    await markQueued(orphan.id, 'Odeslání bylo přerušeno (zavřená stránka / pád)', now)
  }
  return orphans.length
}

/**
 * Resolved history older than 24 h goes away. Writes that are still waiting or that failed are
 * NEVER purged - they hold changes that are not on the server.
 */
export async function purgeExpired(now = Date.now()): Promise<number> {
  const expired = (await dbGetAll()).filter(
    (entry) => entry.resolvedAt !== undefined && now - entry.resolvedAt > HISTORY_RETENTION_MS,
  )
  for (const entry of expired) await dbDelete(entry.id)
  if (expired.length) notifyChanged()
  return expired.length
}
