import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

import LabelTemplatesSettingsTab from '../LabelTemplatesSettingsTab.vue'

const mocks = vi.hoisted(() => ({
  notify: vi.fn(),
  confirm: vi.fn(),
  dialog: vi.fn(),
  getTargets: vi.fn(),
  getGates: vi.fn(),
  getTemplates: vi.fn(),
  getTemplate: vi.fn(),
  create: vi.fn(),
  remove: vi.fn(),
  getRecords: vi.fn(),
  getItems: vi.fn(),
  update: vi.fn(),
  guard: vi.fn(),
  preview: vi.fn(),
  printTestLabel: vi.fn(),
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesLabelTemplatesGetLabelTargets: mocks.getTargets,
  warehouseApiRoutesLabelTemplatesGetLabelGates: mocks.getGates,
  warehouseApiRoutesLabelTemplatesGetLabelTemplates: mocks.getTemplates,
  warehouseApiRoutesLabelTemplatesGetLabelTemplate: mocks.getTemplate,
  warehouseApiRoutesLabelTemplatesCreateLabelTemplate: mocks.create,
  warehouseApiRoutesLabelTemplatesDeleteLabelTemplate: mocks.remove,
  warehouseApiRoutesLabelTemplatesGetLabelRecords: mocks.getRecords,
  warehouseApiRoutesLabelTemplatesGetLabelItems: mocks.getItems,
  warehouseApiRoutesLabelTemplatesUpdateLabelTemplate: mocks.update,
}))

vi.mock('quasar', async (importOriginal) => ({
  ...(await importOriginal<typeof import('quasar')>()),
  useQuasar: () => ({
    notify: mocks.notify,
    dialog: (options: unknown) => {
      mocks.dialog(options)
      return { onOk: (fn: (arg?: unknown) => void) => mocks.confirm.mockImplementation(fn) }
    },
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
const template = (id = 1, target = 'goods_receipt') => ({
  id,
  name: id === 1 ? 'Příjem' : 'Expedice',
  target,
  target_label: target === 'goods_receipt' ? 'Příjemka' : 'Výdejka',
  gate: target,
  gate_label: null,
  printer_code: null,
  layout: layout(),
  catalog: { fields: [{ key: 'product_code', label: 'Kód' }] },
})
// what the list of labels carries of a label (no layout, no catalog)
const listItem = (full: ReturnType<typeof template>) => ({
  id: full.id,
  name: full.name,
  target: full.target,
  target_label: full.target_label,
  gate: full.gate,
  gate_label: full.gate_label,
  printer_code: full.printer_code,
})
const targets = [
  { target: 'goods_receipt', label: 'Příjemka' },
  { target: 'issue_note', label: 'Výdejka' },
]
const gates = [
  { gate: 'goods_receipt', label: 'Příjemka - interní štítek', target: 'goods_receipt' },
  { gate: 'issue_note', label: 'Výdejka - expediční štítek', target: 'issue_note' },
]

const mountTab = async () => {
  const wrapper = mount(LabelTemplatesSettingsTab, {
    global: {
      stubs: {
        LabelEditor: true,
        LabelPreview: true,
        QSelect: true,
        QInput: true,
        PrinterSelect: true,
        QSpace: true,
        QSeparator: true,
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
const selectLabel = (wrapper: Awaited<ReturnType<typeof mountTab>>, id: number) =>
  wrapper.findAllComponents({ name: 'QSelect' })[0]!.vm.$emit('update:modelValue', id)
// the other controls of the label, by their data-test
const control = (wrapper: Awaited<ReturnType<typeof mountTab>>, test: string) =>
  wrapper
    .findAllComponents({ name: 'QSelect' })
    .concat(wrapper.findAllComponents({ name: 'QInput' }))
    .concat(wrapper.findAllComponents({ name: 'PrinterSelect' }))
    .find((c) => c.attributes('data-test') === test)!
const button = (wrapper: Awaited<ReturnType<typeof mountTab>>, test: string) =>
  wrapper.find(`[data-test="${test}"]`)

describe('LabelTemplatesSettingsTab', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    const all = [template(1, 'goods_receipt'), template(2, 'issue_note')]
    mocks.getTargets.mockResolvedValue({ data: { data: targets } })
    mocks.getGates.mockResolvedValue({ data: { data: gates } })
    mocks.getTemplates.mockResolvedValue({ data: { data: all.map(listItem) } })
    mocks.getTemplate.mockImplementation(async ({ path }) => ({
      data: { data: all.find((t) => t.id === path.label_id) },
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
    mocks.update.mockImplementation(async ({ path, body }) => ({
      data: {
        data: {
          ...template(path.label_id),
          ...body,
          printer_code: body.printer_code,
          layout: JSON.parse(JSON.stringify(body.layout)),
        },
      },
    }))
    mocks.create.mockResolvedValue({ data: { data: template(2, 'issue_note') } })
    mocks.remove.mockResolvedValue({ data: { success: true } })
  })

  it('loads the first label with its first record and first item', async () => {
    await mountTab()

    expect(mocks.getTemplate).toHaveBeenCalledWith({ path: { label_id: 1 } })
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
    mocks.getTemplates.mockResolvedValue({ data: { data: [] } })
    const wrapper = await mountTab()

    expect(editor(wrapper).exists()).toBe(false)
    expect(mocks.getTemplate).not.toHaveBeenCalled()
    expect(button(wrapper, 'create').exists()).toBe(true)
    expect(button(wrapper, 'delete').attributes('disabled')).toBeDefined()
  })

  it('survives a document without records', async () => {
    mocks.getRecords.mockResolvedValue({ data: { data: [] } })
    const wrapper = await mountTab()

    expect(mocks.getItems).not.toHaveBeenCalled()
    expect(editor(wrapper).exists()).toBe(true)
  })

  it('offers only the gates printing the document of the label', async () => {
    const wrapper = await mountTab()

    expect(control(wrapper, 'gate').props('options')).toEqual([gates[0]])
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
      path: { label_id: 1 },
      body: {
        name: 'Příjem',
        gate: 'goods_receipt',
        printer_code: null,
        layout: expect.objectContaining({ page: expect.objectContaining({ width_mm: 76 }) }),
      },
    })
    expect(mocks.notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'positive' }))
    expect(button(wrapper, 'save').attributes('disabled')).toBeDefined()
  })

  it.each([
    ['name', 'Jiný název', { name: 'Jiný název' }],
    ['gate', null, { gate: null }],
    ['printer', 'ZEBRA-1', { printer_code: 'ZEBRA-1' }],
  ])('saves a changed %s even though the layout is untouched', async (test, value, expected) => {
    const wrapper = await mountTab()

    control(wrapper, test).vm.$emit('update:modelValue', value)
    await flushPromises()
    expect(button(wrapper, 'save').attributes('disabled')).toBeUndefined()
    await button(wrapper, 'save').trigger('click')
    await flushPromises()

    expect(mocks.update).toHaveBeenCalledWith(
      expect.objectContaining({ body: expect.objectContaining(expected) }),
    )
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

  it('switches the label at once when nothing is edited', async () => {
    const wrapper = await mountTab()

    selectLabel(wrapper, 2)
    await flushPromises()

    expect(mocks.getTemplate).toHaveBeenLastCalledWith({ path: { label_id: 2 } })
    expect(mocks.dialog).not.toHaveBeenCalled()
  })

  it('reloads the preview records only when the document changes', async () => {
    const wrapper = await mountTab()
    mocks.getRecords.mockClear()

    selectLabel(wrapper, 2) // a label of another document
    await flushPromises()

    expect(mocks.getRecords).toHaveBeenCalledWith(
      expect.objectContaining({ path: { target: 'issue_note' } }),
    )
  })

  it('asks before throwing away edits when switching the label', async () => {
    const wrapper = await mountTab()
    ;(editor(wrapper).props('modelValue') as ReturnType<typeof layout>).page.dpi = 600
    await flushPromises()
    mocks.getTemplate.mockClear()

    selectLabel(wrapper, 2)
    await flushPromises()
    expect(mocks.getTemplate).not.toHaveBeenCalled()

    mocks.confirm()
    await flushPromises()
    expect(mocks.getTemplate).toHaveBeenCalledWith({ path: { label_id: 2 } })
  })

  it('creates a label from the dialog and opens it', async () => {
    const wrapper = await mountTab()
    mocks.getTemplate.mockClear()

    await button(wrapper, 'create').trigger('click')
    expect(mocks.dialog).toHaveBeenCalledWith(
      expect.objectContaining({ componentProps: { targets } }),
    )
    await mocks.confirm({ name: 'Expedice', target: 'issue_note' })
    await flushPromises()

    expect(mocks.create).toHaveBeenCalledWith({ body: { name: 'Expedice', target: 'issue_note' } })
    expect(mocks.getTemplate).toHaveBeenCalledWith({ path: { label_id: 2 } })
    expect(mocks.notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'positive' }))
  })

  it('opens nothing when the creation is refused', async () => {
    mocks.create.mockResolvedValue({ error: { detail: 'taken' } })
    const wrapper = await mountTab()
    mocks.getTemplate.mockClear()

    await button(wrapper, 'create').trigger('click')
    await mocks.confirm({ name: 'Příjem', target: 'goods_receipt' })
    await flushPromises()

    expect(mocks.getTemplate).not.toHaveBeenCalled()
    expect(mocks.notify).not.toHaveBeenCalled()
  })

  it('deletes only after confirmation and opens the next label', async () => {
    const wrapper = await mountTab()
    mocks.getTemplates.mockResolvedValue({ data: { data: [listItem(template(2, 'issue_note'))] } })

    await button(wrapper, 'delete').trigger('click')
    await flushPromises()
    expect(mocks.remove).not.toHaveBeenCalled()

    mocks.confirm()
    await flushPromises()

    expect(mocks.remove).toHaveBeenCalledWith({ path: { label_id: 1 } })
    expect(mocks.getTemplate).toHaveBeenLastCalledWith({ path: { label_id: 2 } })
  })

  it('empties the tab when the last label is deleted', async () => {
    const wrapper = await mountTab()
    mocks.getTemplates.mockResolvedValue({ data: { data: [] } })

    await button(wrapper, 'delete').trigger('click')
    mocks.confirm()
    await flushPromises()

    expect(editor(wrapper).exists()).toBe(false)
  })

  it('keeps the label when the deletion fails', async () => {
    mocks.remove.mockResolvedValue({ error: { detail: 'boom' } })
    const wrapper = await mountTab()

    await button(wrapper, 'delete').trigger('click')
    mocks.confirm()
    await flushPromises()

    expect(editor(wrapper).exists()).toBe(true)
    expect(mocks.notify).not.toHaveBeenCalled()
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
