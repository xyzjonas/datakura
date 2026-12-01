import { IN_PROGRESS_HEADER } from './types'

const API_PREFIX = '/api/v1/'
const SAFE_METHODS = new Set(['GET', 'HEAD', 'OPTIONS'])

/**
 * POSTs that do not change anything (lookups, previews) or must never fire hours later
 * (printing, mailing, auth), so the queue would only do harm.
 */
const EXCLUDED_PATHS = [
  /^auth\//,
  /^warehouse\/barcode-lookup$/,
  /\/preview(-[a-z]+)?$/,
  /\/import\/preview$/,
  /\/pdf$/,
  /^document-templates\/apply-page$/,
  /^printers\/(print|check-status)(\/|$)/,
  /^printers\/[^/]+\/(ping|test-print)$/,
  /^email-settings\/test-/,
  /^data-import$/,
  /^norms\/backfill$/,
]

/** Writes the user cares about - these get the timeout + retry + ledger protection */
export function isProtectedWrite(method: string, pathname: string): boolean {
  if (SAFE_METHODS.has(method.toUpperCase())) return false
  if (!pathname.startsWith(API_PREFIX)) return false
  const relative = pathname.slice(API_PREFIX.length)
  return !EXCLUDED_PATHS.some((pattern) => pattern.test(relative))
}

/**
 * The server never saw / finished the request: gateway & timeout statuses and the
 * "original is still processing" marker of the idempotency middleware. Treated like a network
 * failure (retry later), everything else is a definitive answer.
 */
export function isTransientResponse(response: Response): boolean {
  if ([408, 429, 502, 503, 504].includes(response.status)) return true
  return response.status === 409 && response.headers.get(IN_PROGRESS_HEADER) === '1'
}
