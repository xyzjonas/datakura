import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { computed, ref } from 'vue'
import { entry } from '@/test/write-queue-fixtures'
import type { LedgerEntry } from '@/offline/types'
import WriteQueueBanner from '../layout/WriteQueueBanner.vue'
import PendingWriteMarker from '../PendingWriteMarker.vue'
import WriteQueueEntryCard from '../WriteQueueEntryCard.vue'

const entries = ref<LedgerEntry[]>([])
const replayNow = vi.fn()

vi.mock('@/composables/use-write-queue', () => ({
  useWriteQueue: () => {
    const pending = computed(() => entries.value.filter((e) => e.status === 'queued'))
    const failed = computed(() => entries.value.filter((e) => e.status === 'failed'))
    return {
      pending,
      failed,
      replaying: ref(false),
      replayNow,
      subjectState: (subject: string) => {
        if (failed.value.some((e) => e.subjects.includes(subject))) return 'failed'
        if (pending.value.some((e) => e.subjects.includes(subject))) return 'queued'
        return undefined
      },
    }
  },
}))

installQuasarPlugin()

const stubs = { 'router-link': true, RouterLink: true }

beforeEach(() => {
  entries.value = []
  replayNow.mockReset()
})

describe('WriteQueueBanner', () => {
  const mountBanner = () => mount(WriteQueueBanner, { global: { stubs } })

  it('is empty when nothing waits', () => {
    const wrapper = mountBanner()
    expect(wrapper.find('[data-testid="write-queue-critical-banner"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="write-queue-pending-banner"]').exists()).toBe(false)
  })

  it('shows an amber reminder with a replay button for queued writes', async () => {
    entries.value = [entry({ id: 'a' }), entry({ id: 'b' })]
    const wrapper = mountBanner()

    const banner = wrapper.get('[data-testid="write-queue-pending-banner"]')
    expect(banner.text()).toContain('2 změn čeká na odeslání')
    await wrapper.get('[data-testid="write-queue-replay"]').trigger('click')
    expect(replayNow).toHaveBeenCalledOnce()
  })

  it('shows a big red critical banner when a replayed write was rejected', () => {
    entries.value = [entry({ id: 'a', status: 'failed' })]
    const wrapper = mountBanner()

    expect(wrapper.get('[data-testid="write-queue-critical-banner"]').text()).toContain(
      'KRITICKÁ CHYBA',
    )
    expect(wrapper.find('[data-testid="write-queue-critical-link"]').exists()).toBe(true)
  })

  it('critical wins over the pending reminder', () => {
    entries.value = [entry({ id: 'a', status: 'failed' }), entry({ id: 'b' })]
    const wrapper = mountBanner()

    expect(wrapper.find('[data-testid="write-queue-critical-banner"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="write-queue-pending-banner"]').exists()).toBe(false)
  })

  it('does not count history (replayed / acknowledged) as an issue', () => {
    entries.value = [
      entry({ id: 'a', status: 'replayed' }),
      entry({ id: 'b', status: 'acknowledged' }),
    ]
    const wrapper = mountBanner()

    expect(wrapper.find('[data-testid="write-queue-critical-banner"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="write-queue-pending-banner"]').exists()).toBe(false)
  })
})

describe('PendingWriteMarker', () => {
  const mountMarker = (subject: string) =>
    mount(PendingWriteMarker, { props: { subject }, global: { stubs } })

  it.each([
    ['warehouse-order:IN-1', 'queued', 'pending-write-queued'],
    ['inbound-item:3', 'queued', 'pending-write-queued'],
    ['warehouse-order:OTHER', 'queued', undefined],
    ['inbound-item:4', 'queued', undefined],
    ['outbound-item:3', 'queued', undefined], // same id, other table
  ])('%s (%s) -> %s', (subject, status, expected) => {
    entries.value = [entry({ id: 'a', status: status as LedgerEntry['status'] })]
    const wrapper = mountMarker(subject)

    const marker = wrapper.find('[data-testid^="pending-write-"]')
    expect(marker.exists()).toBe(expected !== undefined)
    if (expected) expect(marker.attributes('data-testid')).toBe(expected)
  })

  it('turns red for a failed write, and failed wins over queued', () => {
    entries.value = [entry({ id: 'a' }), entry({ id: 'b', status: 'failed' })]
    const wrapper = mountMarker('warehouse-order:IN-1')

    expect(wrapper.find('[data-testid="pending-write-failed"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="pending-write-queued"]').exists()).toBe(false)
  })

  it('is gone once the write was replayed', () => {
    entries.value = [entry({ id: 'a', status: 'replayed' })]
    expect(
      mountMarker('warehouse-order:IN-1').find('[data-testid^="pending-write-"]').exists(),
    ).toBe(false)
  })
})

describe('WriteQueueEntryCard', () => {
  it('explains a critical failure: what, why, how to fix, and the request inputs', async () => {
    const wrapper = mount(WriteQueueEntryCard, {
      props: {
        entry: entry({
          id: 'a',
          status: 'failed',
          failure: {
            at: 1,
            status: 500,
            statusText: 'Err',
            message: '500: item is gone',
            body: '',
          },
        }),
      },
    })

    expect(wrapper.text()).toContain('Uskladnění položky 3 příjemky IN-1 na lokaci A1')
    expect(wrapper.get('[data-testid="write-queue-failure-message"]').text()).toBe(
      '500: item is gone',
    )
    expect(wrapper.text()).toContain('Uskladněte položku ručně.')
    expect(wrapper.text()).toContain('POST /api/v1/warehouse/orders-incoming/IN-1/items/3/putaway')
    expect(wrapper.text()).toContain('"new_location_code": "A1"')
    await wrapper.get('[data-testid="write-queue-acknowledge"]').trigger('click')
    expect(wrapper.emitted('acknowledge')).toHaveLength(1)
  })

  it.each(['queued', 'replayed', 'acknowledged'] as const)(
    '%s entries have no acknowledge button',
    (status) => {
      const wrapper = mount(WriteQueueEntryCard, { props: { entry: entry({ id: 'a', status }) } })
      expect(wrapper.find('[data-testid="write-queue-acknowledge"]').exists()).toBe(false)
    },
  )

  it('copes with a body that is not JSON', () => {
    const wrapper = mount(WriteQueueEntryCard, {
      props: { entry: entry({ id: 'a', body: new Uint8Array([1, 2, 3]).buffer as ArrayBuffer }) },
    })
    expect(wrapper.text()).toContain('3 B')
  })
})
