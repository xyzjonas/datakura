// @vitest-environment node
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { dbReset } from '../ledger-db'
import { listEntries } from '../ledger'
import { configureResilientFetch, resilientFetch } from '../resilient-fetch'

const PUTAWAY = 'http://localhost/api/v1/warehouse/orders-incoming/IN-1/items/3/putaway'
const post = (url = PUTAWAY, extra: RequestInit = {}) =>
  resilientFetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': 'tok' },
    body: JSON.stringify({ new_location_code: 'A1' }),
    ...extra,
  })

const onQueued = vi.fn()
const onSuccess = vi.fn()
const sleep = vi.fn(async () => undefined)

function stubFetch(...outcomes: (Response | Error | 'hang')[]) {
  const mock = vi.fn<typeof fetch>((_url, init) => {
    const next = outcomes.shift() ?? new Response('{"ok":true}', { status: 200 })
    if (next === 'hang') {
      return new Promise((_resolve, reject) => {
        init?.signal?.addEventListener('abort', () =>
          reject(new DOMException('aborted', 'AbortError')),
        )
      })
    }
    return next instanceof Error ? Promise.reject(next) : Promise.resolve(next)
  })
  vi.stubGlobal('fetch', mock)
  return mock
}

const keyOf = (mock: ReturnType<typeof stubFetch>, call: number) =>
  new Headers(mock.mock.calls[call][1]?.headers).get('Idempotency-Key')

beforeEach(async () => {
  await dbReset()
  vi.clearAllMocks()
  configureResilientFetch({ onQueued, onSuccess, sleep })
})
afterEach(() => vi.unstubAllGlobals())

describe('reads', () => {
  it('are passed through untouched - no ledger, no idempotency key, no retry', async () => {
    const fetchMock = stubFetch(new TypeError('offline'))

    await expect(resilientFetch('http://localhost/api/v1/products')).rejects.toThrow('offline')

    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(await listEntries()).toEqual([])
    expect(onQueued).not.toHaveBeenCalled()
  })

  it('unprotected POSTs (login) are passed through too', async () => {
    const fetchMock = stubFetch(new TypeError('offline'))

    await expect(
      resilientFetch('http://localhost/api/v1/auth/login', { method: 'POST', body: '{}' }),
    ).rejects.toThrow('offline')

    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(await listEntries()).toEqual([])
  })
})

describe('writes', () => {
  it('go through on the first try: key sent, body kept, ledger left clean', async () => {
    const fetchMock = stubFetch()

    const response = await post()

    expect(response.status).toBe(200)
    expect(fetchMock).toHaveBeenCalledTimes(1)
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe(PUTAWAY)
    expect(keyOf(fetchMock, 0)).toMatch(/^[0-9a-f-]{36}$/)
    expect(new Headers(init?.headers).get('X-CSRFToken')).toBe('tok')
    expect(new TextDecoder().decode(init?.body as ArrayBuffer)).toBe('{"new_location_code":"A1"}')
    expect(await listEntries()).toEqual([])
    expect(onSuccess).toHaveBeenCalledWith({ queuedWaiting: false })
  })

  it('persist the intent BEFORE the request leaves (write-ahead)', async () => {
    let ledgerAtSend: unknown[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        ledgerAtSend = await listEntries()
        return new Response('{}')
      }),
    )

    await post()

    expect(ledgerAtSend).toHaveLength(1)
    expect(ledgerAtSend[0]).toMatchObject({ status: 'sending', method: 'POST' })
  })

  it('send the double-encoded API path', async () => {
    const fetchMock = stubFetch()

    await post('http://localhost/api/v1/products/AB%2F12', { method: 'PUT' })

    expect(fetchMock.mock.calls[0][0]).toBe('http://localhost/api/v1/products/AB%252F12')
  })

  it('retry once after a network error, under the SAME idempotency key', async () => {
    const fetchMock = stubFetch(new TypeError('offline'))

    const response = await post()

    expect(response.status).toBe(200)
    expect(fetchMock).toHaveBeenCalledTimes(2)
    expect(sleep).toHaveBeenCalledOnce()
    expect(keyOf(fetchMock, 1)).toBe(keyOf(fetchMock, 0))
    expect(onQueued).not.toHaveBeenCalled()
    expect(await listEntries()).toEqual([])
  })

  it('retry once after a timeout', async () => {
    // fake-indexeddb schedules through setImmediate - leave that one real
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    try {
      const fetchMock = stubFetch('hang')
      const pending = post()
      await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1))
      await vi.advanceTimersByTimeAsync(10_001)

      expect((await pending).status).toBe(200)
      expect(fetchMock).toHaveBeenCalledTimes(2)
    } finally {
      vi.useRealTimers()
    }
  })

  it.each([
    ['network errors', [new TypeError('a'), new TypeError('b')]],
    ['gateway errors', [new Response('', { status: 502 }), new Response('', { status: 504 })]],
    ['network error then 503', [new TypeError('a'), new Response('', { status: 503 })]],
  ])(
    'are QUEUED after two failed attempts (%s) - 202 + X-Queued, nothing is lost',
    async (_, outcomes) => {
      const fetchMock = stubFetch(...outcomes)

      const response = await post()

      expect(fetchMock).toHaveBeenCalledTimes(2)
      expect(response.status).toBe(202)
      expect(response.ok).toBe(true)
      expect(response.headers.get('X-Queued')).toBe('1')
      const json = await response.json()
      expect(json).toMatchObject({ queued: true, data: null, success: true })

      const [entry] = await listEntries()
      expect(entry).toMatchObject({ status: 'queued', method: 'POST', url: PUTAWAY })
      expect(entry.id).toBe(keyOf(fetchMock, 0))
      expect(entry.id).toBe(json.queue_id)
      expect(new Headers(entry.headers).get('Idempotency-Key')).toBe(entry.id)
      expect(new TextDecoder().decode(entry.body!)).toBe('{"new_location_code":"A1"}')
      expect(entry.events[0]).toMatchObject({ type: 'queued' })
      expect(entry.subjects).toEqual(['warehouse-order:IN-1', 'inbound-item:3'])
      expect(onQueued).toHaveBeenCalledWith({
        id: entry.id,
        title: expect.stringContaining('IN-1'),
      })
    },
  )

  it('queued writes make a later successful write ask for a background replay', async () => {
    stubFetch(new TypeError('a'), new TypeError('b'))
    await post()
    stubFetch()

    await post()

    expect(onSuccess).toHaveBeenLastCalledWith({ queuedWaiting: true })
  })

  describe('definitive answers are returned as they are, never queued', () => {
    it.each([400, 401, 403, 404, 409, 422, 500])('%s', async (status) => {
      const fetchMock = stubFetch(new Response('{"error":"x"}', { status }))

      const response = await post()

      expect(response.status).toBe(status)
      expect(fetchMock).toHaveBeenCalledTimes(1)
      expect(await listEntries()).toEqual([])
      expect(onQueued).not.toHaveBeenCalled()
    })
  })

  it('a caller abort is not a connectivity problem: rethrown, not queued', async () => {
    const controller = new AbortController()
    stubFetch('hang')

    const pending = post(PUTAWAY, { signal: controller.signal })
    await new Promise((resolve) => setTimeout(resolve, 5))
    controller.abort()

    await expect(pending).rejects.toThrow()
    expect(await listEntries()).toEqual([])
    expect(onQueued).not.toHaveBeenCalled()
  })

  it('keep working without a ledger (IndexedDB unavailable)', async () => {
    const fetchMock = stubFetch()
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => undefined)
    const open = vi.spyOn(indexedDB, 'open').mockImplementation(() => {
      throw new Error('no storage')
    })
    await dbReset().catch(() => undefined)
    try {
      expect((await post()).status).toBe(200)
      expect(fetchMock).toHaveBeenCalledTimes(1)
    } finally {
      open.mockRestore()
      warn.mockRestore()
    }
  })

  it('every write gets its own key', async () => {
    const fetchMock = stubFetch()
    await post()
    await post()
    expect(keyOf(fetchMock, 0)).not.toBe(keyOf(fetchMock, 1))
  })
})
