// @vitest-environment node
import { beforeEach, describe, expect, it } from 'vitest'
import { dbReset } from '../ledger-db'
import {
  acknowledge,
  listEntries,
  listQueued,
  markNetworkFailure,
  markQueued,
  markRejected,
  markReplayAttempt,
  markReplayed,
  ORPHAN_AFTER_MS,
  purgeExpired,
  recordSending,
  recoverOrphans,
  discardSent,
} from '../ledger'
import { HISTORY_RETENTION_MS } from '../types'
import { write } from './helpers'

const HOUR = 60 * 60 * 1000
const failure = { at: 1, status: 500, statusText: 'x', message: 'boom', body: '' }

beforeEach(async () => {
  await dbReset()
})

describe('write-ahead', () => {
  it('persists the intent before anything is sent', async () => {
    const entry = await recordSending(write({ id: 'a' }), 1000)

    expect(entry).toMatchObject({ id: 'a', status: 'sending', attempts: 1, createdAt: 1000 })
    expect(entry.title).toContain('IN-1')
    expect(entry.path).toBe('/api/v1/warehouse/orders-incoming/IN-1/items/3/putaway')
    expect(await listEntries()).toHaveLength(1)
    expect(await listQueued()).toHaveLength(0)
  })

  it('a request that got through is forgotten', async () => {
    await recordSending(write({ id: 'a' }))
    await discardSent('a')
    expect(await listEntries()).toEqual([])
  })
})

describe('life cycle', () => {
  it('queued -> replayed with an audit trail', async () => {
    await recordSending(write({ id: 'a' }), 1)
    await markQueued('a', 'timeout', 2)
    await markReplayAttempt('a', 3)
    await markNetworkFailure('a', 'offline', 4)
    await markReplayAttempt('a', 5)
    await markReplayed('a', 'ok', 6)

    const [entry] = await listEntries()
    expect(entry.status).toBe('replayed')
    expect(entry.attempts).toBe(3)
    expect(entry.resolvedAt).toBe(6)
    expect(entry.events.map((e) => e.type)).toEqual([
      'queued',
      'replay-attempt',
      'network-failure',
      'replay-attempt',
      'replayed',
    ])
  })

  it('a rejection is kept as a critical failure with the server reason', async () => {
    await recordSending(write({ id: 'a' }))
    await markQueued('a', 'timeout')
    await markRejected('a', failure)

    const [entry] = await listEntries()
    expect(entry.status).toBe('failed')
    expect(entry.failure?.message).toBe('boom')
    expect(entry.resolvedAt).toBeUndefined()
  })

  it('only a failed write can be acknowledged', async () => {
    await recordSending(write({ id: 'ok' }))
    await markQueued('ok', 'x')
    await recordSending(write({ id: 'bad' }))
    await markRejected('bad', failure)

    await acknowledge('ok', 10)
    await acknowledge('bad', 10)

    const byId = Object.fromEntries((await listEntries()).map((e) => [e.id, e]))
    expect(byId.ok.status).toBe('queued')
    expect(byId.bad.status).toBe('acknowledged')
    expect(byId.bad.resolvedAt).toBe(10)
  })

  it('updating an unknown id is a no-op', async () => {
    expect(await markQueued('missing', 'x')).toBeUndefined()
  })

  it('keeps the event log bounded', async () => {
    await recordSending(write({ id: 'a' }))
    await markQueued('a', 'first')
    for (let i = 0; i < 200; i++) await markNetworkFailure('a', `n${i}`)

    const [entry] = await listEntries()
    expect(entry.events.length).toBeLessThanOrEqual(60)
    expect(entry.events[0].type).toBe('queued')
    expect(entry.events.at(-1)?.detail).toBe('n199')
  })
})

describe('listQueued', () => {
  it('returns queued writes in the order they were made', async () => {
    await recordSending(write({ id: 'late' }), 300)
    await recordSending(write({ id: 'early' }), 100)
    await recordSending(write({ id: 'mid' }), 200)
    for (const id of ['late', 'early', 'mid']) await markQueued(id, 'x')

    expect((await listQueued()).map((e) => e.id)).toEqual(['early', 'mid', 'late'])
  })
})

describe('recoverOrphans', () => {
  it.each([
    [ORPHAN_AFTER_MS + 1, 1, 'queued'],
    [ORPHAN_AFTER_MS - 1000, 0, 'sending'],
  ])('age %s ms -> recovered %s', async (age, recovered, status) => {
    await recordSending(write({ id: 'a' }), 0)

    expect(await recoverOrphans(age)).toBe(recovered)
    expect((await listEntries())[0].status).toBe(status)
  })
})

describe('purgeExpired (24 h retention)', () => {
  it.each([
    ['replayed', HISTORY_RETENTION_MS + HOUR, true],
    ['replayed', HISTORY_RETENTION_MS - HOUR, false],
    ['acknowledged', HISTORY_RETENTION_MS + HOUR, true],
  ])('%s resolved %s ms ago is purged: %s', async (status, age, purged) => {
    await recordSending(write({ id: 'a' }), 0)
    await markQueued('a', 'x', 0)
    if (status === 'replayed') await markReplayed('a', 'ok', 0)
    else {
      await markRejected('a', failure)
      await acknowledge('a', 0)
    }

    await purgeExpired(age)

    expect(await listEntries()).toHaveLength(purged ? 0 : 1)
  })

  it('NEVER purges unsent or unresolved-failed writes, however old', async () => {
    await recordSending(write({ id: 'queued' }), 0)
    await markQueued('queued', 'x', 0)
    await recordSending(write({ id: 'failed' }), 0)
    await markRejected('failed', failure)
    await recordSending(write({ id: 'sending' }), 0)

    expect(await purgeExpired(100 * HISTORY_RETENTION_MS)).toBe(0)
    expect(await listEntries()).toHaveLength(3)
  })
})
