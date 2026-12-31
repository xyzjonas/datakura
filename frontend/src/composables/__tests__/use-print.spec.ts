import { beforeEach, describe, expect, it, vi } from 'vitest'

import { usePrint } from '@/composables/use-print'

const mocks = vi.hoisted(() => ({
  printBarcode: vi.fn(),
  printDocument: vi.fn(),
  printRecord: vi.fn(),
  startPdf: vi.fn(),
  getPdf: vi.fn(),
  testLabel: vi.fn(),
  notify: vi.fn(),
  dialog: vi.fn(),
  user: { value: {} as Record<string, unknown> },
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesPrintersPrintBarcode: mocks.printBarcode,
  warehouseApiRoutesPrintersPrintDocument: mocks.printDocument,
  warehouseApiRoutesPrintersPrintRecord: mocks.printRecord,
  warehouseApiRoutesPdfJobsStartPdfJob: mocks.startPdf,
  warehouseApiRoutesPdfJobsGetPdfJob: mocks.getPdf,
  warehouseApiRoutesLabelTemplatesTestPrintLabel: mocks.testLabel,
}))

vi.mock('@/components/selects/PrinterPickDialog.vue', () => ({ default: {} }))

vi.mock('quasar', async (importOriginal) => ({
  ...(await importOriginal<typeof import('quasar')>()),
  useQuasar: () => ({ notify: mocks.notify, dialog: mocks.dialog }),
}))

vi.mock('@/composables/use-api', () => ({
  useApi: () => ({ onResponse: (response: { data?: unknown }) => response.data }),
}))

vi.mock('@/composables/use-auth', () => ({ useAuth: () => ({ user: mocks.user }) }))

const ok = (code: string) => ({ data: { data: { printer_code: code, copies: 1 } } })

/** a Quasar dialog chain that answers with `code` (or cancels when it is null) */
const answerDialog = (code: string | null) => {
  const chain = {
    onOk: (cb: (c: string) => void) => {
      if (code) cb(code)
      return chain
    },
    onCancel: (cb: () => void) => {
      if (!code) cb()
      return chain
    },
    onDismiss: () => chain,
  }
  mocks.dialog.mockReturnValue(chain)
}

describe('usePrint', () => {
  beforeEach(() => {
    Object.values(mocks).forEach((m) => 'mockReset' in m && m.mockReset())
    mocks.user.value = {}
  })

  it('lets the server use the default barcode printer when the user has one', async () => {
    mocks.user.value = { default_barcode_printer: { code: 'ZEBRA-1' } }
    mocks.printBarcode.mockResolvedValue(ok('ZEBRA-1'))

    await expect(usePrint().printBarcode('ABC', 'text')).resolves.toBe(true)

    expect(mocks.dialog).not.toHaveBeenCalled()
    expect(mocks.printBarcode).toHaveBeenCalledWith({
      query: { printer_code: undefined },
      body: { barcode: 'ABC', text: 'text', options: undefined },
    })
    expect(mocks.notify).toHaveBeenCalled()
  })

  it('asks for a printer when there is no default and prints on the chosen one', async () => {
    answerDialog('PICKED')
    mocks.printBarcode.mockResolvedValue(ok('PICKED'))

    await usePrint().printBarcode('ABC')

    expect(mocks.dialog).toHaveBeenCalledWith(
      expect.objectContaining({ componentProps: { printerType: 'zebra' } }),
    )
    expect(mocks.printBarcode.mock.calls[0]?.[0].query.printer_code).toBe('PICKED')
  })

  it('does not send anything when the picker is cancelled', async () => {
    answerDialog(null)

    await expect(usePrint().printBarcode('ABC')).resolves.toBe(false)

    expect(mocks.printBarcode).not.toHaveBeenCalled()
  })

  describe('at a gate of the order flow', () => {
    const context = { gate: 'goods_receipt', recordCode: 'P-1', itemId: 7 } as const
    const gateBody = { gate: 'goods_receipt', record_code: 'P-1', item_id: 7 }

    it('sends the gate and leaves the printer to the server, even without a default', async () => {
      mocks.printBarcode.mockResolvedValue(ok('GATE-PRINTER'))

      await expect(usePrint().printBarcode('ABC', 'name', undefined, context)).resolves.toBe(true)

      expect(mocks.dialog).not.toHaveBeenCalled()
      expect(mocks.printBarcode).toHaveBeenCalledWith({
        query: { printer_code: undefined },
        body: { barcode: 'ABC', text: 'name', options: undefined, ...gateBody },
      })
    })

    it('sends the gate of every label of a batch', async () => {
      mocks.printBarcode.mockResolvedValue(ok('GATE-PRINTER'))
      const labels = [
        { barcode: 'A', context },
        { barcode: 'B', context: { ...context, itemId: 8 } },
      ]

      await expect(usePrint().printBarcodes(labels)).resolves.toBe(2)

      expect(mocks.dialog).not.toHaveBeenCalled()
      expect(mocks.printBarcode.mock.calls.map((c) => c[0].body)).toEqual([
        { barcode: 'A', text: '', ...gateBody },
        { barcode: 'B', text: '', ...gateBody, item_id: 8 },
      ])
    })

    it('reports failure when the server refuses (e.g. no printer anywhere)', async () => {
      mocks.printBarcode.mockResolvedValue({ data: undefined })

      await expect(usePrint().printBarcode('ABC', '', undefined, context)).resolves.toBe(false)

      expect(mocks.notify).not.toHaveBeenCalled()
    })
  })

  describe('printBarcodes', () => {
    const labels = [
      { barcode: 'A', text: 'one' },
      { barcode: 'B' },
      { barcode: 'C', text: 'three' },
    ]

    it('prints every label with one printer prompt and one notification', async () => {
      answerDialog('PICKED')
      mocks.printBarcode.mockResolvedValue(ok('PICKED'))

      await expect(usePrint().printBarcodes(labels)).resolves.toBe(3)

      expect(mocks.dialog).toHaveBeenCalledTimes(1)
      expect(mocks.printBarcode.mock.calls.map((c) => c[0].body)).toEqual([
        { barcode: 'A', text: 'one' },
        { barcode: 'B', text: '' },
        { barcode: 'C', text: 'three' },
      ])
      expect(mocks.notify).toHaveBeenCalledTimes(1)
    })

    it('does nothing for an empty list', async () => {
      await expect(usePrint().printBarcodes([])).resolves.toBe(0)
      expect(mocks.dialog).not.toHaveBeenCalled()
      expect(mocks.printBarcode).not.toHaveBeenCalled()
    })

    it('sends nothing when the printer picker is cancelled', async () => {
      answerDialog(null)
      await expect(usePrint().printBarcodes(labels)).resolves.toBe(0)
      expect(mocks.printBarcode).not.toHaveBeenCalled()
    })

    it('stops at the first refused label and reports how many went out', async () => {
      mocks.user.value = { default_barcode_printer: { code: 'ZEBRA-1' } }
      mocks.printBarcode
        .mockResolvedValueOnce(ok('ZEBRA-1'))
        .mockResolvedValueOnce({ data: undefined })

      await expect(usePrint().printBarcodes(labels)).resolves.toBe(1)

      expect(mocks.printBarcode).toHaveBeenCalledTimes(2)
      expect(mocks.notify).toHaveBeenCalledTimes(1)
    })
  })

  it('routes documents by the document default - a barcode default does not count', async () => {
    mocks.user.value = { default_barcode_printer: { code: 'ZEBRA-1' } }
    answerDialog('OFFICE')
    mocks.printDocument.mockResolvedValue(ok('OFFICE'))

    await usePrint().printDocument(new Blob(['%PDF']), 'a.pdf', { copies: 2 })

    expect(mocks.dialog).toHaveBeenCalledWith(
      expect.objectContaining({ componentProps: { printerType: 'document' } }),
    )
    const call = mocks.printDocument.mock.calls[0]?.[0]
    expect(call.query).toEqual({ printer_code: 'OFFICE', copies: 2 })
    expect(call.body.file.name).toBe('a.pdf')
  })

  it('reports failure when the API refuses the job', async () => {
    mocks.user.value = { default_document_printer: { code: 'OFFICE' } }
    mocks.printDocument.mockResolvedValue({ data: undefined })

    await expect(usePrint().printDocument(new Blob(['x']))).resolves.toBe(false)

    expect(mocks.notify).not.toHaveBeenCalled()
  })

  it('prints a record on the default document printer without asking', async () => {
    mocks.user.value = { default_document_printer: { code: 'OFFICE' } }
    mocks.printRecord.mockResolvedValue(ok('OFFICE'))

    await expect(usePrint().printRecord('delivery_note', 'OP-1')).resolves.toBe(true)

    expect(mocks.dialog).not.toHaveBeenCalled()
    expect(mocks.printRecord).toHaveBeenCalledWith({
      query: { printer_code: undefined },
      body: { target: 'delivery_note', record_code: 'OP-1', options: undefined },
    })
  })

  it('opens the rendered PDF of a record in a new tab', async () => {
    const tab = { location: { href: '' }, close: vi.fn() }
    const open = vi.spyOn(window, 'open').mockReturnValue(tab as unknown as Window)
    mocks.startPdf.mockResolvedValue({ data: { data: { job_id: 'j1' } } })
    mocks.getPdf.mockResolvedValue({
      data: { data: { state: 'succeeded', url: 'http://x/media/rendered-pdfs/a.pdf' } },
    })

    await expect(usePrint().openRecordPdf('issue_note', 'V-1')).resolves.toBe(true)

    expect(mocks.startPdf).toHaveBeenCalledWith({
      body: { kind: 'document_template', target: 'issue_note', record_code: 'V-1' },
    })
    expect(tab.location.href).toContain('rendered-pdfs/a.pdf')
    open.mockRestore()
  })

  it('opens no tab when the PDF job fails', async () => {
    const tab = { location: { href: '' }, close: vi.fn() }
    const open = vi.spyOn(window, 'open').mockReturnValue(tab as unknown as Window)
    mocks.startPdf.mockResolvedValue({ data: { data: { job_id: 'j1' } } })
    mocks.getPdf.mockResolvedValue({ data: { data: { state: 'failed', error: 'boom' } } })

    await expect(usePrint().openRecordPdf('goods_receipt', 'P-1')).resolves.toBe(false)

    expect(tab.close).toHaveBeenCalled()
    expect(tab.location.href).toBe('')
    expect(mocks.notify).toHaveBeenCalledWith(expect.objectContaining({ message: 'boom' }))
    open.mockRestore()
  })

  it('opens the printer picker for a record when no document default exists', async () => {
    mocks.user.value = { default_barcode_printer: { code: 'ZEBRA-1' } }
    answerDialog('PICKED')
    mocks.printRecord.mockResolvedValue(ok('PICKED'))

    await usePrint().printRecord('issue_note', 'V-1')

    expect(mocks.dialog).toHaveBeenCalledWith(
      expect.objectContaining({ componentProps: { printerType: 'document' } }),
    )
    expect(mocks.printRecord.mock.calls[0]?.[0].query.printer_code).toBe('PICKED')
  })

  it('does not print a record when the picker is cancelled', async () => {
    answerDialog(null)

    await expect(usePrint().printRecord('goods_receipt', 'P-1')).resolves.toBe(false)

    expect(mocks.printRecord).not.toHaveBeenCalled()
  })

  describe('printTestLabel', () => {
    const layout = { page: { width_mm: 60, height_mm: 30 } } as never

    it('sends the draft layout to the default barcode printer', async () => {
      mocks.user.value = { default_barcode_printer: { code: 'ZEBRA-1' } }
      mocks.testLabel.mockResolvedValue(ok('ZEBRA-1'))

      const result = await usePrint().printTestLabel('goods_receipt', 'REC-1', 2, layout)

      expect(result).toBe(true)
      expect(mocks.testLabel).toHaveBeenCalledWith({
        path: { target: 'goods_receipt' },
        query: { printer_code: undefined },
        body: { record_code: 'REC-1', item_index: 2, layout },
      })
      expect(mocks.notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'positive' }))
    })

    it('asks for a printer when there is no default and prints nothing on cancel', async () => {
      answerDialog(null)

      const result = await usePrint().printTestLabel('goods_receipt', 'REC-1', 2, layout)

      expect(result).toBe(false)
      expect(mocks.testLabel).not.toHaveBeenCalled()
    })

    it('reports a failed print', async () => {
      mocks.user.value = { default_barcode_printer: { code: 'ZEBRA-1' } }
      mocks.testLabel.mockResolvedValue({ data: undefined })

      expect(await usePrint().printTestLabel('goods_receipt', 'REC-1', 2, layout)).toBe(false)
      expect(mocks.notify).not.toHaveBeenCalled()
    })
  })
})
