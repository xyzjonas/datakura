import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

import LabelTemplatesSettingsTab from '../LabelTemplatesSettingsTab.vue'

const mocks = vi.hoisted(() => ({
  notify: vi.fn(),
  confirm: vi.fn(),
  getTargets: vi.fn(),
  getTemplate: vi.fn(),
  getRecords: vi.fn(),
  getItems: vi.fn(),
  update: vi.fn(),
  reset: vi.fn(),
  guard: vi.fn(),
  preview: vi.fn(),
  printTestLabel: vi.fn(),
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesLabelTemplatesGetLabelTargets: mocks.getTargets,
  warehouseApiRoutesLabelTemplatesGetLabelTemplate: mocks.getTemplate,
  warehouseApiRoutesLabelTemplatesGetLabelRecords: mocks.getRecords,
  warehouseApiRoutesLabelTemplatesGetLabelItems: mocks.getItems,
  warehouseApiRoutesLabelTemplatesUpdateLabelTemplate: mocks.update,
  warehouseApiRoutesLabelTemplatesResetLabelTemplate: mocks.reset,
}))

vi.mock('quasar', async (importOriginal) => ({
  ...(await importOriginal<typeof import('quasar')>()),
  useQuasar: () => ({
    notify: mocks.notify,
    dialog: () => ({ onOk: (fn: () => void) => mocks.confirm.mockImplementation(fn) }),
  }),
}))

vi.mock('@/composables/use-unsaved-changes-guard', () => ({ useUnsavedChangesGuard: mocks.guard }))

vi.mock('@/composables/use-api', () => ({
  useApi: () => ({ onResponse: (response: { data?: unknown }) => response.data }),
}))

vi.mock('@/composables/use-print', () => ({
  usePrint: () => ({ printTestLabel: mocks.printTestLabel }),
}))

vi.mock('@/composables/use-label-preview', () => ({
  useLabelPreview: (...args: unknown[]) => {
    mocks.preview(...args)
    return { preview: ref(undefined), failed: ref(false), loading: ref(false) }
  },
}))

const layout = () => ({
  page: {
    width_mm: 100,
    height_mm: 50,
    dpi: 203,
    margin_mm: 3,
    align: 'center',
    barcode_height_mm: 12,
  },
  top: [{ key: 'product_name', show_label: false }],
  middle: [{ key: 'product_code', barcode: true }],
  bottom: [],
})
const template = (target = 'goods_receipt', isDefault = true) => ({
  target,
  label: target === 'goods_receipt' ? 'Příjemka' : 'Výdejka',
  is_default: isDefault,
  layout: layout(),
  catalog: { fields: [{ key: 'product_code', label: 'Kód' }] },
})
const targets = [
  { target: 'goods_receipt', label: 'Příjemka', is_default: true },
  { target: 'issue_note', label: 'Výdejka', is_default: true },
]

const mountTab = async () => {
  const wrapper = mount(LabelTemplatesSettingsTab, {
    global: {
      stubs: {
        LabelEditor: true,
        LabelPreview: true,
        QSelect: true,
        QSpace: true,
        QBadge: true,
        QTooltip: true,
        QItem: true,
        QItemSection: true,
        QBtn: {
          props: ['disable', 'loading'],
          emits: ['click'],
          template: '<button :disabled="disable" @click="$emit(\'click\')" />',
        },
      },
    },
  })
  await flushPromises()
  return wrapper
}

const editor = (wrapper: Awaited<ReturnType<typeof mountTab>>) =>
  wrapper.findComponent({ name: 'LabelEditor' })
// the first select of the tab picks the label
const selectLabel = (wrapper: Awaited<ReturnType<typeof mountTab>>, target: string) =>
  wrapper.findAllComponents({ name: 'QSelect' })[0]!.vm.$emit('update:modelValue', target)
const button = (wrapper: Awaited<ReturnType<typeof mountTab>>, test: string) =>
  wrapper.find(`[data-test="${test}"]`)

describe('LabelTemplatesSettingsTab', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mocks.getTargets.mockResolvedValue({ data: { data: targets } })
    mocks.getTemplate.mockImplementation(async ({ path }) => ({
      data: { data: template(path.target) },
    }))
    mocks.getRecords.mockResolvedValue({
      data: {
        data: [
          { code: 'REC-1', label: 'REC-1' },
          { code: 'REC-2', label: 'REC-2' },
        ],
      },
    })
    mocks.getItems.mockResolvedValue({
      data: {
        data: [
          { index: 1, label: 'A' },
          { index: 2, label: 'B' },
        ],
      },
    })
    mocks.update.mockImplementation(async ({ body }) => ({
      data: {
        data: { ...template(), is_default: false, layout: JSON.parse(JSON.stringify(body.layout)) },
      },
    }))
    mocks.reset.mockResolvedValue({ data: { data: template() } })
  })

  it('loads the first label with its first record and first item', async () => {
    await mountTab()

    expect(mocks.getTemplate).toHaveBeenCalledWith({ path: { target: 'goods_receipt' } })
    expect(mocks.getRecords).toHaveBeenCalledWith({
      path: { target: 'goods_receipt' },
      query: { q: undefined },
    })
    expect(mocks.getItems).toHaveBeenCalledWith({
      path: { target: 'goods_receipt', record_code: 'REC-1' },
    })
    // the preview is fed with the target, the record and the item
    const [target, record, item] = mocks.preview.mock.calls[0]! as { value: unknown }[]
    expect([target!.value, record!.value, item!.value]).toEqual(['goods_receipt', 'REC-1', 1])
  })

  it('arms the unsaved-changes guard', async () => {
    await mountTab()

    expect(mocks.guard).toHaveBeenCalledOnce()
  })

  it('shows nothing but the controls when there is no label', async () => {
    mocks.getTargets.mockResolvedValue({ data: { data: [] } })
    const wrapper = await mountTab()

    expect(editor(wrapper).exists()).toBe(false)
    expect(mocks.getTemplate).not.toHaveBeenCalled()
  })

  it('survives a document without records', async () => {
    mocks.getRecords.mockResolvedValue({ data: { data: [] } })
    const wrapper = await mountTab()

    expect(mocks.getItems).not.toHaveBeenCalled()
    expect(editor(wrapper).exists()).toBe(true)
  })

  it('is clean until edited, then saves the draft and is clean again', async () => {
    const wrapper = await mountTab()
    expect(button(wrapper, 'save').attributes('disabled')).toBeDefined()

    const draft = editor(wrapper).props('modelValue') as ReturnType<typeof layout>
    draft.page.width_mm = 76
    await flushPromises()
    expect(button(wrapper, 'save').attributes('disabled')).toBeUndefined()

    await button(wrapper, 'save').trigger('click')
    await flushPromises()

    expect(mocks.update).toHaveBeenCalledWith({
      path: { target: 'goods_receipt' },
      body: {
        layout: expect.objectContaining({ page: expect.objectContaining({ width_mm: 76 }) }),
      },
    })
    expect(mocks.notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'positive' }))
    expect(button(wrapper, 'save').attributes('disabled')).toBeDefined()
  })

  it('stays dirty and silent when saving fails', async () => {
    mocks.update.mockResolvedValue({ error: { detail: 'boom' } })
    const wrapper = await mountTab()
    ;(editor(wrapper).props('modelValue') as ReturnType<typeof layout>).page.dpi = 300
    await flushPromises()

    await button(wrapper, 'save').trigger('click')
    await flushPromises()

    expect(mocks.notify).not.toHaveBeenCalled()
    expect(button(wrapper, 'save').attributes('disabled')).toBeUndefined()
  })

  it('resets to the default only after confirmation', async () => {
    mocks.getTemplate.mockResolvedValue({ data: { data: template('goods_receipt', false) } })
    const wrapper = await mountTab()

    await button(wrapper, 'reset').trigger('click')
    await flushPromises()
    expect(mocks.reset).not.toHaveBeenCalled()

    mocks.confirm()
    await flushPromises()

    expect(mocks.reset).toHaveBeenCalledWith({ path: { target: 'goods_receipt' } })
    expect(mocks.notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'positive' }))
  })

  it('cannot reset a label that is already the default', async () => {
    const wrapper = await mountTab()

    expect(button(wrapper, 'reset').attributes('disabled')).toBeDefined()
  })

  it('switches the label at once when nothing is edited', async () => {
    const wrapper = await mountTab()

    selectLabel(wrapper, 'issue_note')
    await flushPromises()

    expect(mocks.getTemplate).toHaveBeenLastCalledWith({ path: { target: 'issue_note' } })
  })

  it('asks before throwing away edits when switching the label', async () => {
    const wrapper = await mountTab()
    ;(editor(wrapper).props('modelValue') as ReturnType<typeof layout>).page.dpi = 600
    await flushPromises()
    mocks.getTemplate.mockClear()

    selectLabel(wrapper, 'issue_note')
    await flushPromises()
    expect(mocks.getTemplate).not.toHaveBeenCalled()

    mocks.confirm()
    await flushPromises()
    expect(mocks.getTemplate).toHaveBeenCalledWith({ path: { target: 'issue_note' } })
  })

  it('test-prints the draft layout over the previewed item', async () => {
    mocks.printTestLabel.mockResolvedValue(true)
    const wrapper = await mountTab()
    const draft = editor(wrapper).props('modelValue') as ReturnType<typeof layout>
    draft.page.width_mm = 60 // unsaved edit - the test print must carry it
    await flushPromises()

    await button(wrapper, 'test-print').trigger('click')
    await flushPromises()

    expect(mocks.printTestLabel).toHaveBeenCalledWith(
      'goods_receipt',
      'REC-1',
      1,
      expect.objectContaining({ page: expect.objectContaining({ width_mm: 60 }) }),
    )
  })

  it('cannot test-print without a previewed item', async () => {
    mocks.getRecords.mockResolvedValue({ data: { data: [] } })
    const wrapper = await mountTab()

    expect(button(wrapper, 'test-print').attributes('disabled')).toBeDefined()
  })
})
