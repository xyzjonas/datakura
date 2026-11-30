import { beforeEach, describe, expect, it, vi } from 'vitest'

import { usePrint } from '@/composables/use-print'

const mocks = vi.hoisted(() => ({
  printBarcode: vi.fn(),
  printDocument: vi.fn(),
  printRecord: vi.fn(),
  notify: vi.fn(),
  dialog: vi.fn(),
  user: { value: {} as Record<string, unknown> },
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesPrintersPrintBarcode: mocks.printBarcode,
  warehouseApiRoutesPrintersPrintDocument: mocks.printDocument,
  warehouseApiRoutesPrintersPrintRecord: mocks.printRecord,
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
})
