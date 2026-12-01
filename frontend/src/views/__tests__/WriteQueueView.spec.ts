import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { computed, ref } from 'vue'
import { entry } from '@/test/write-queue-fixtures'
import type { LedgerEntry } from '@/offline/types'
import WriteQueueView from '../WriteQueueView.vue'

const entries = ref<LedgerEntry[]>([])
const replayNow = vi.fn()
const acknowledge = vi.fn()
const dialogCreate = vi.hoisted(() => vi.fn())

vi.mock('@/composables/use-write-queue', () => ({
  useWriteQueue: () => ({
    pending: computed(() => entries.value.filter((e) => e.status === 'queued')),
    failed: computed(() => entries.value.filter((e) => e.status === 'failed')),
    history: computed(() =>
      entries.value.filter((e) => e.status === 'replayed' || e.status === 'acknowledged'),
    ),
    replaying: ref(false),
    replayNow,
    acknowledge,
  }),
}))

vi.mock('quasar', async (importOriginal) => ({
  ...(await importOriginal<typeof import('quasar')>()),
  Dialog: { create: dialogCreate },
}))

installQuasarPlugin()

const cards = (wrapper: ReturnType<typeof mount>, status: string) =>
  wrapper.findAll(`[data-testid="write-queue-entry-${status}"]`)

beforeEach(() => {
  entries.value = []
  replayNow.mockReset()
  acknowledge.mockReset()
  dialogCreate.mockReset()
})

describe('WriteQueueView', () => {
  it('lists the missed requests right away and replays on demand', async () => {
    entries.value = [entry({ id: 'a' }), entry({ id: 'b' })]
    const wrapper = mount(WriteQueueView)

    expect(cards(wrapper, 'queued')).toHaveLength(2)
    await wrapper.get('[data-testid="write-queue-replay-all"]').trigger('click')
    expect(replayNow).toHaveBeenCalledOnce()
  })

  it('disables the replay button when nothing is queued', () => {
    entries.value = [entry({ id: 'a', status: 'replayed' })]
    const wrapper = mount(WriteQueueView)

    expect(
      wrapper.get('[data-testid="write-queue-replay-all"]').attributes('disabled'),
    ).toBeDefined()
  })

  it('keeps the history hidden until the filter is toggled', async () => {
    entries.value = [
      entry({ id: 'a' }),
      entry({ id: 'b', status: 'replayed' }),
      entry({ id: 'c', status: 'acknowledged' }),
    ]
    const wrapper = mount(WriteQueueView)
    expect(cards(wrapper, 'replayed')).toHaveLength(0)
    expect(cards(wrapper, 'acknowledged')).toHaveLength(0)

    await wrapper.get('[data-testid="write-queue-history"]').trigger('click')

    expect(cards(wrapper, 'replayed')).toHaveLength(1)
    expect(cards(wrapper, 'acknowledged')).toHaveLength(1)
  })

  it('shows critical failures first, and only acknowledging after a confirmation clears them', async () => {
    entries.value = [entry({ id: 'bad', status: 'failed', title: 'Přesun položky 7' })]
    let confirm: () => void = () => undefined
    dialogCreate.mockReturnValue({ onOk: (cb: () => void) => (confirm = cb) })
    const wrapper = mount(WriteQueueView)
    expect(wrapper.text()).toContain('vyžaduje ruční opravu (1)')

    await wrapper.get('[data-testid="write-queue-acknowledge"]').trigger('click')

    // nothing is cleared until the dialog is confirmed
    expect(dialogCreate).toHaveBeenCalledOnce()
    expect(dialogCreate.mock.calls[0][0].message).toContain('Přesun položky 7')
    expect(acknowledge).not.toHaveBeenCalled()

    confirm()
    expect(acknowledge).toHaveBeenCalledWith('bad')
  })
})
