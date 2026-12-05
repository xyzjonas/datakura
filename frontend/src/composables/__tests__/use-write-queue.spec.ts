import { beforeEach, describe, expect, it, vi } from 'vitest'
import { dbReset } from '@/offline/ledger-db'
import { markQueued, markRejected, recordSending } from '@/offline/ledger'
import type { NewWrite } from '@/offline/ledger'
import { useWriteQueue } from '../use-write-queue'

const requestReplay = vi.hoisted(() => vi.fn())
vi.mock('@/offline/replay-trigger', () => ({ requestReplay }))

const write = (id: string, url: string): NewWrite => ({
  id,
  method: 'POST',
  url,
  headers: [],
  body: new TextEncoder().encode('{"new_location_code":"A1"}').buffer as ArrayBuffer,
})
const PUTAWAY = (order: string, item: number) =>
  `http://localhost/api/v1/warehouse/orders-incoming/${order}/items/${item}/putaway`

beforeEach(async () => {
  await dbReset()
  requestReplay.mockReset()
})

describe('useWriteQueue', () => {
  it('follows the ledger: queued -> pending, rejected -> failed (critical), acknowledged -> history', async () => {
    const queue = useWriteQueue()
    await recordSending(write('a', PUTAWAY('IN-1', 3)))
    await markQueued('a', 'timeout')
    await recordSending(write('b', PUTAWAY('IN-2', 4)))
    await markQueued('b', 'timeout')

    await vi.waitFor(() => expect(queue.pending.value.map((e) => e.id).sort()).toEqual(['a', 'b']))
    expect(queue.failed.value).toEqual([])

    await markRejected('b', { at: 1, status: 500, statusText: '', message: 'boom', body: '' })
    await vi.waitFor(() => expect(queue.failed.value.map((e) => e.id)).toEqual(['b']))
    expect(queue.pending.value.map((e) => e.id)).toEqual(['a'])

    await queue.acknowledge('b')
    expect(queue.failed.value).toEqual([])
    expect(queue.history.value.map((e) => [e.id, e.status])).toEqual([['b', 'acknowledged']])
  })

  it('tells which records are pending / failed by subject', async () => {
    const queue = useWriteQueue()
    await recordSending(write('a', PUTAWAY('IN-1', 3)))
    await markQueued('a', 'timeout')
    await recordSending(write('b', PUTAWAY('IN-2', 4)))
    await markRejected('b', { at: 1, status: 403, statusText: '', message: 'no', body: '' })
    await vi.waitFor(() => expect(queue.entries.value).toHaveLength(2))

    expect(queue.subjectState('warehouse-order:IN-1')).toBe('queued')
    expect(queue.subjectState('inbound-item:3')).toBe('queued')
    expect(queue.subjectState('warehouse-order:IN-2')).toBe('failed')
    expect(queue.subjectState('warehouse-order:IN-3')).toBeUndefined()
  })

  it('replayNow replays through the worker and refreshes', async () => {
    const queue = useWriteQueue()
    requestReplay.mockResolvedValue({ ran: true, replayed: 0, rejected: 0, networkDown: false })

    await queue.replayNow()

    expect(requestReplay).toHaveBeenCalledWith(true)
    expect(queue.replaying.value).toBe(false)
  })
})
