// @vitest-environment node
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { dbReset } from '../ledger-db'
import { listEntries, markQueued, recordSending } from '../ledger'
import { replayQueue } from '../replay'
import { HISTORY_RETENTION_MS } from '../types'
import { write } from './helpers'

async function queue(id: string, createdAt: number) {
  await recordSending(write({ id }), createdAt)
  await markQueued(id, 'timeout', createdAt)
}

const byId = async () => Object.fromEntries((await listEntries()).map((e) => [e.id, e]))

function fetchReturning(...responses: (Response | Error)[]) {
  const mock = vi.fn<typeof fetch>(async () => {
    const next = responses.shift()
    if (next instanceof Error) throw next
    return next ?? new Response('{}', { status: 200 })
  })
  return mock
}

beforeEach(async () => {
  await dbReset()
})

describe('replayQueue', () => {
  it('replays in the original order and marks the writes replayed', async () => {
    await queue('second', 2)
    await queue('first', 1)
    const fetchImpl = fetchReturning()

    const summary = await replayQueue({ fetchImpl, now: () => 50 })

    expect(summary).toEqual({ ran: true, replayed: 2, rejected: 0, networkDown: false })
    const order = fetchImpl.mock.calls.map(([, init]) =>
      new Headers(init?.headers).get('x-csrftoken'),
    )
    expect(order).toEqual(['tok', 'tok'])
    const entries = await byId()
    expect(entries.first.status).toBe('replayed')
    expect(entries.second.resolvedAt).toBe(50)
    expect(entries.first.events.map((e) => e.type)).toEqual([
      'queued',
      'replay-attempt',
      'replayed',
    ])
  })

  it('sends exactly what was stored (url, method, headers, body)', async () => {
    await queue('a', 1)
    const fetchImpl = fetchReturning()

    await replayQueue({ fetchImpl })

    const [url, init] = fetchImpl.mock.calls[0]
    expect(url).toBe('http://localhost/api/v1/warehouse/orders-incoming/IN-1/items/3/putaway')
    expect(init?.method).toBe('POST')
    expect(init?.credentials).toBe('same-origin')
    expect(new TextDecoder().decode(init?.body as ArrayBuffer)).toBe('{"new_location_code":"A1"}')
  })

  it('does nothing when the queue is empty', async () => {
    const fetchImpl = fetchReturning()
    expect(await replayQueue({ fetchImpl })).toMatchObject({ ran: true, replayed: 0 })
    expect(fetchImpl).not.toHaveBeenCalled()
  })

  it('records when the server had already applied the write (idempotent replay)', async () => {
    await queue('a', 1)

    await replayQueue({
      fetchImpl: fetchReturning(new Response('{}', { headers: { 'Idempotent-Replayed': 'true' } })),
    })

    expect((await byId()).a.events.at(-1)?.detail).toContain('už požadavek zpracoval')
  })

  describe('network trouble keeps the rest queued, in order', () => {
    it.each([
      ['network error', new TypeError('Failed to fetch')],
      ['gateway timeout', new Response('', { status: 504 })],
      ['service unavailable', new Response('', { status: 503 })],
      [
        'idempotency in progress',
        new Response('', { status: 409, headers: { 'Idempotency-In-Progress': '1' } }),
      ],
    ])('%s', async (_, failure) => {
      await queue('a', 1)
      await queue('b', 2)
      const fetchImpl = fetchReturning(failure)

      const summary = await replayQueue({ fetchImpl })

      expect(summary).toMatchObject({ networkDown: true, replayed: 0, rejected: 0 })
      expect(fetchImpl).toHaveBeenCalledTimes(1) // b was not even tried
      const entries = await byId()
      expect(entries.a.status).toBe('queued')
      expect(entries.a.events.map((e) => e.type)).toContain('network-failure')
      expect(entries.b.status).toBe('queued')
    })

    it('a timeout counts as network trouble', async () => {
      await queue('a', 1)
      const fetchImpl = vi.fn<typeof fetch>(
        (_url, init) =>
          new Promise((_resolve, reject) => {
            init?.signal?.addEventListener('abort', () =>
              reject(new DOMException('x', 'AbortError')),
            )
          }),
      )

      const summary = await replayQueue({ fetchImpl, timeoutMs: 10 })

      expect(summary.networkDown).toBe(true)
      expect((await byId()).a.status).toBe('queued')
    })

    it('succeeds on the next run', async () => {
      await queue('a', 1)
      await replayQueue({ fetchImpl: fetchReturning(new TypeError('offline')) })
      await replayQueue({ fetchImpl: fetchReturning() })

      const entry = (await byId()).a
      expect(entry.status).toBe('replayed')
      expect(entry.attempts).toBe(3)
    })
  })

  describe('definitive server errors are CRITICAL', () => {
    it.each([
      [400, 'Bad Request'],
      [401, 'Unauthorized'],
      [403, 'Forbidden'],
      [404, 'Not Found'],
      [422, 'Unprocessable'],
      [500, 'Server Error'],
    ])('%s is flagged, with the reason and the inputs kept', async (status, statusText) => {
      await queue('a', 1)
      const body = JSON.stringify({ error: { error_code: 'X_1', exception: 'item missing' } })

      const summary = await replayQueue({
        fetchImpl: fetchReturning(new Response(body, { status, statusText })),
        now: () => 99,
      })

      expect(summary).toMatchObject({ rejected: 1, replayed: 0, networkDown: false })
      const entry = (await byId()).a
      expect(entry.status).toBe('failed')
      expect(entry.resolvedAt).toBeUndefined() // never ages out by itself
      expect(entry.failure).toMatchObject({ status, at: 99 })
      expect(entry.failure?.message).toContain('item missing')
      expect(entry.failure?.body).toBe(body)
      expect(new TextDecoder().decode(entry.body!)).toContain('A1')
    })

    it('does not replay a failed write again, but carries on with the later ones', async () => {
      await queue('a', 1)
      await queue('b', 2)
      const fetchImpl = fetchReturning(new Response('nope', { status: 500 }))

      const first = await replayQueue({ fetchImpl })
      expect(first).toMatchObject({ rejected: 1, replayed: 1 })
      expect(fetchImpl).toHaveBeenCalledTimes(2)

      await replayQueue({ fetchImpl })
      expect(fetchImpl).toHaveBeenCalledTimes(2) // nothing left to replay
      const entries = await byId()
      expect(entries.a.status).toBe('failed')
      expect(entries.b.status).toBe('replayed')
    })

    it('truncates huge error pages', async () => {
      await queue('a', 1)
      await replayQueue({
        fetchImpl: fetchReturning(new Response('x'.repeat(50_000), { status: 500 })),
      })
      expect((await byId()).a.failure?.body.length).toBe(4000)
    })
  })

  it('recovers writes whose page died mid-request and replays them', async () => {
    await recordSending(write({ id: 'orphan' }), 0)

    const summary = await replayQueue({ fetchImpl: fetchReturning(), now: () => 10 * 60 * 1000 })

    expect(summary.replayed).toBe(1)
    expect((await byId()).orphan.events.map((e) => e.type)).toContain('queued')
  })

  it('purges history older than 24 h while it is at it', async () => {
    await queue('old', 0)
    await replayQueue({ fetchImpl: fetchReturning(), now: () => 0 })

    await replayQueue({ fetchImpl: fetchReturning(), now: () => HISTORY_RETENTION_MS + 1 })

    expect(await listEntries()).toEqual([])
  })

  it('only one context replays at a time (Web Locks)', async () => {
    await queue('a', 1)
    const held: (() => void)[] = []
    const request = vi.fn(async (_name: string, _opts: unknown, cb: (l: unknown) => unknown) => {
      // the lock is already taken elsewhere
      held.push(() => undefined)
      return cb(null)
    })
    vi.stubGlobal('navigator', { locks: { request } })
    try {
      const fetchImpl = fetchReturning()
      const summary = await replayQueue({ fetchImpl })

      expect(summary.ran).toBe(false)
      expect(fetchImpl).not.toHaveBeenCalled()
      expect((await byId()).a.status).toBe('queued')
    } finally {
      vi.unstubAllGlobals()
    }
  })
})
