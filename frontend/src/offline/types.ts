/** Write ledger - shared by the page and the service worker, so keep it free of Vue / Quasar */

/**
 * sending   - attempt in flight (written ahead, so a crash / tab close mid-request is recoverable)
 * queued    - network failure, waits for a background replay
 * replayed  - replay went through
 * failed    - replay reached the server but was REJECTED - critical, needs manual correction
 * acknowledged - a failed write the user confirmed to have corrected manually
 */
export type LedgerStatus = 'sending' | 'queued' | 'replayed' | 'failed' | 'acknowledged'

export type LedgerEventType =
  | 'queued'
  | 'recovered'
  | 'replay-attempt'
  | 'network-failure'
  | 'replayed'
  | 'rejected'
  | 'acknowledged'

export interface LedgerEvent {
  at: number
  type: LedgerEventType
  detail?: string
}

export interface LedgerFailure {
  at: number
  status: number
  statusText: string
  /** the reason, as reported by the server */
  message: string
  /** raw (truncated) response body */
  body: string
}

export interface LedgerEntry {
  /** also the `Idempotency-Key` header: the server applies a key at most once */
  id: string
  createdAt: number
  method: string
  /** final absolute URL that is fetched (already API-path encoded) */
  url: string
  /** human readable path (decoded, with the query) */
  path: string
  headers: [string, string][]
  body: ArrayBuffer | null
  /** what the write does, in human words */
  title: string
  /** hint what to do when the write has to be redone by hand */
  fixHint: string
  /** entity tags (`warehouse-order:CODE`, `warehouse-item:12`...) to mark pending records in the UI */
  subjects: string[]
  status: LedgerStatus
  attempts: number
  events: LedgerEvent[]
  failure?: LedgerFailure
  /** when it was replayed / acknowledged - history is kept 24 h from here */
  resolvedAt?: number
}

export const IDEMPOTENCY_HEADER = 'Idempotency-Key'
export const IN_PROGRESS_HEADER = 'Idempotency-In-Progress'
export const QUEUED_HEADER = 'X-Queued'
export const REPLAY_SYNC_TAG = 'datakura-replay-writes'
export const HISTORY_RETENTION_MS = 24 * 60 * 60 * 1000
