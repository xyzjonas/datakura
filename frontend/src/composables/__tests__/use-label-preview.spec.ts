import { flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope, nextTick, ref } from 'vue'

import type { LabelTarget } from '@/client'
import type { LabelLayout } from '@/components/settings/label-templates/types'
import { useLabelPreview } from '../use-label-preview'

const mocks = vi.hoisted(() => ({ preview: vi.fn() }))

vi.mock('@/client', () => ({
  warehouseApiRoutesLabelTemplatesPreviewLabel: mocks.preview,
}))

const result = (svg: string) => ({
  response: { ok: true },
  data: {
    success: true,
    data: { svg, zpl: '^XA^XZ', width_dots: 1, height_dots: 1, warnings: [] },
  },
})
const layoutOf = (width: number) => ({ page: { width_mm: width } }) as unknown as LabelLayout

const setup = (record: string | null = 'REC-1', item: number | null = 1) => {
  const target = ref<LabelTarget | undefined>('goods_receipt')
  const recordCode = ref<string | undefined>(record ?? undefined)
  const itemIndex = ref<number | undefined>(item ?? undefined)
  const layout = ref<LabelLayout | undefined>(layoutOf(100))
  const scope = effectScope()
  const label = scope.run(() => useLabelPreview(target, recordCode, itemIndex, layout, 300))!
  return { target, recordCode, itemIndex, layout, label, scope }
}

describe('useLabelPreview', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    mocks.preview.mockReset()
    mocks.preview.mockImplementation(async ({ body }) => result(`w${body.layout.page.width_mm}`))
  })
  afterEach(() => vi.useRealTimers())

  it('renders right away for the initial item', async () => {
    const { label, scope } = setup()
    await flushPromises()

    expect(mocks.preview).toHaveBeenCalledWith({
      path: { target: 'goods_receipt' },
      body: { record_code: 'REC-1', item_index: 1, layout: layoutOf(100) },
    })
    expect(label.preview.value?.svg).toBe('w100')
    scope.stop()
  })

  it.each([
    ['no record', null, 1],
    ['no item', 'REC-1', null],
  ])('does not render with %s', async (_name, record, item) => {
    const { label, scope } = setup(record, item)
    await flushPromises()

    expect(mocks.preview).not.toHaveBeenCalled()
    expect(label.preview.value).toBeUndefined()
    scope.stop()
  })

  it('renders item index 0 (an index is not a flag)', async () => {
    const { scope } = setup('REC-1', 0)
    await flushPromises()

    expect(mocks.preview).toHaveBeenCalledOnce()
    scope.stop()
  })

  it('debounces edits of the layout (also nested ones)', async () => {
    const { layout, label, scope } = setup()
    await flushPromises()
    mocks.preview.mockClear()

    layout.value!.page.width_mm = 80
    await nextTick()
    layout.value!.page.width_mm = 76
    await vi.advanceTimersByTimeAsync(299)
    expect(mocks.preview).not.toHaveBeenCalled()

    await vi.advanceTimersByTimeAsync(1)
    expect(mocks.preview).toHaveBeenCalledOnce()
    expect(label.preview.value?.svg).toBe('w76')
    scope.stop()
  })

  it('renders at once when the record or the item changes', async () => {
    const { recordCode, itemIndex, scope } = setup()
    await flushPromises()
    mocks.preview.mockClear()

    recordCode.value = 'REC-2'
    await flushPromises()
    itemIndex.value = 2
    await flushPromises()

    expect(mocks.preview).toHaveBeenCalledTimes(2)
    expect(mocks.preview).toHaveBeenLastCalledWith(
      expect.objectContaining({
        body: expect.objectContaining({ record_code: 'REC-2', item_index: 2 }),
      }),
    )
    scope.stop()
  })

  it('keeps the last good preview when a render fails', async () => {
    const { layout, label, scope } = setup()
    await flushPromises()
    mocks.preview.mockResolvedValueOnce({ response: { ok: false }, data: undefined })

    layout.value!.page.width_mm = 50
    await vi.advanceTimersByTimeAsync(300)

    expect(label.failed.value).toBe(true)
    expect(label.preview.value?.svg).toBe('w100')
    scope.stop()
  })

  it('recovers after a failure and survives a thrown request', async () => {
    const { layout, label, scope } = setup()
    await flushPromises()
    mocks.preview.mockRejectedValueOnce(new Error('offline'))

    layout.value!.page.width_mm = 50
    await vi.advanceTimersByTimeAsync(300)
    expect(label.failed.value).toBe(true)
    expect(label.loading.value).toBe(false)

    layout.value!.page.width_mm = 60
    await vi.advanceTimersByTimeAsync(300)
    expect(label.failed.value).toBe(false)
    expect(label.preview.value?.svg).toBe('w60')
    scope.stop()
  })

  it('ignores a slow answer that a newer render has overtaken', async () => {
    const { layout, label, scope } = setup()
    await flushPromises()
    let release: (v: unknown) => void = () => {}
    mocks.preview.mockImplementationOnce(() => new Promise((resolve) => (release = resolve)))

    layout.value!.page.width_mm = 50
    await vi.advanceTimersByTimeAsync(300) // slow request in flight
    layout.value!.page.width_mm = 60
    await vi.advanceTimersByTimeAsync(300) // newer one answers first
    release(result('w50'))
    await flushPromises()

    expect(label.preview.value?.svg).toBe('w60')
    scope.stop()
  })

  it('drops the previous label when the target changes', async () => {
    const { target, recordCode, label, scope } = setup()
    await flushPromises()

    recordCode.value = undefined
    target.value = 'issue_note'
    await flushPromises()

    expect(label.preview.value).toBeUndefined()
    scope.stop()
  })
})
