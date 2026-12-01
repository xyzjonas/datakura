# Offline write queue (PWA network resilience)

Warehouse workers lose connectivity (metal racks, Faraday-cage effect). Every **write**
(POST / PUT / PATCH / DELETE on `/api/v1/`) is therefore protected; reads are not.

## Flow

1. `resilientFetch` (`frontend/src/offline/resilient-fetch.ts`) is the SDK client's `fetch`.
2. The write is stored in IndexedDB first (write-ahead ledger, status `sending`) and sent with an
   `Idempotency-Key` (= ledger id), 10 s timeout, one retry after 1 s - same key.
3. Success -> the ledger entry is dropped. Definitive server answers (4xx/5xx other than the
   transient ones below) are returned to the caller as usual and are never queued.
4. Network failure / timeout / 408, 429, 502, 503, 504 / idempotency "in progress" 409 -> status
   `queued`, the caller gets `202` + `X-Queued: 1` (body `{ queued: true, data: null }`), a warning
   toast is shown and the service worker is asked to replay.
5. Replay (`replay.ts`) runs in the service worker (Background Sync tag + message), guarded by a
   Web Lock; without a worker (dev server) the page runs the very same engine. It is triggered by:
   a later successful write, the `online` event, a 30 s page timer while something waits,
   and the manual "Odeslat nyní" button. Order is kept (FIFO); a network failure stops the run.
6. A replay the server **rejects** (any other non-2xx) marks the entry `failed` = CRITICAL:
   red banner on every page until the entry is acknowledged on the diagnostics page
   (`/diagnostics/write-queue`) after the user confirms the change was fixed manually.
   The entry keeps the server's reason, a how-to-fix hint and the request inputs.

## Retention

Replayed / acknowledged entries are shown in the history (toggle) and removed after 24 h.
Queued and failed entries are **never** purged - they hold changes that are not on the server.

## Backend

`IdempotencyKeyMiddleware` stores the outcome of a write per (user, key) for 48 h
(`IdempotencyRecord`); a repeat returns the stored response (`Idempotent-Replayed: true`), a
concurrent repeat gets `409` + `Idempotency-In-Progress: 1`. 401/403/408/429/5xx outcomes are not
stored, so those can be retried. This is what makes retrying a write that timed out safe.

## Not protected (on purpose)

Reads, auth, barcode lookup, previews / PDFs, printing, e-mail tests, data import
(see `frontend/src/offline/policy.ts`).

## Known limits

The ledger lives in one browser profile (no cross-device sync). Screens that need data from a
queued write's response (e.g. the id of a just-created record) get an empty `data` until replayed.
