import {
  warehouseApiRoutesDocumentTemplatesExportDocumentPdf,
  warehouseApiRoutesLabelTemplatesTestPrintLabel,
  warehouseApiRoutesPrintersPrintBarcode,
  warehouseApiRoutesPrintersPrintDocument,
  warehouseApiRoutesPrintersPrintRecord,
  type DocumentTarget,
  type LabelGate,
  type LabelLayoutSchema,
  type LabelTarget,
  type PrinterSchema,
  type PrintOptionsSchema,
} from '@/client'
import PrinterPickDialog from '@/components/selects/PrinterPickDialog.vue'
import { useQuasar } from 'quasar'
import { useApi } from './use-api'
import { useAuth } from './use-auth'

type PrinterType = NonNullable<PrinterSchema['printer_type']>

/**
 * Where in the order flow a label is printed: the server prints the label (and on the
 * printer) configured for the gate, over the order item of the record.
 */
export interface LabelGateContext {
  gate: LabelGate
  recordCode: string
  /** id of the order item of the record */
  itemId: number
}

const gateBody = (context?: LabelGateContext) =>
  context ? { gate: context.gate, record_code: context.recordCode, item_id: context.itemId } : {}

/**
 * Print requests. The kind of print decides which printer is used: barcodes go to the
 * user's default barcode (Zebra) printer, documents to the default document printer.
 * Without a default the user is asked (the dialog explains how to set one up).
 */
export const usePrint = () => {
  const $q = useQuasar()
  const { user } = useAuth()
  const { onResponse } = useApi()

  // undefined = let the server use the default, null = user cancelled the dialog
  const pickPrinter = (type: PrinterType): Promise<string | undefined | null> => {
    const current =
      type === 'document'
        ? user.value?.default_document_printer
        : user.value?.default_barcode_printer
    if (current) return Promise.resolve(undefined)

    return new Promise((resolve) => {
      $q.dialog({ component: PrinterPickDialog, componentProps: { printerType: type } })
        .onOk((code: string) => resolve(code))
        .onCancel(() => resolve(null))
        .onDismiss(() => resolve(null))
    })
  }

  const notifyQueued = (printerCode: string) =>
    $q.notify({ type: 'positive', message: `Tisk odeslán na ${printerCode}` })

  /**
   * A plain barcode label; with a gate `context` the label configured for the gate is
   * printed instead - on the printer of the gate, else on the user's default one (the
   * server decides, so the user is not asked).
   */
  const printBarcode = async (
    barcode: string,
    text = '',
    options?: PrintOptionsSchema,
    context?: LabelGateContext,
  ) => {
    const printerCode = context ? undefined : await pickPrinter('zebra')
    if (printerCode === null) return false
    const response = onResponse(
      await warehouseApiRoutesPrintersPrintBarcode({
        query: { printer_code: printerCode },
        body: { barcode, text, options, ...gateBody(context) },
      }),
    )
    if (response?.data) notifyQueued(response.data.printer_code)
    return !!response?.data
  }

  /**
   * Prints a whole batch of labels in one go (one printer prompt, one notification).
   * Stops at the first failure and returns how many labels were sent.
   */
  const printBarcodes = async (
    labels: { barcode: string; text?: string; context?: LabelGateContext }[],
  ) => {
    if (labels.length === 0) return 0
    const printerCode = labels[0]?.context ? undefined : await pickPrinter('zebra')
    if (printerCode === null) return 0
    let sent = 0
    let usedPrinter = ''
    for (const label of labels) {
      const response = onResponse(
        await warehouseApiRoutesPrintersPrintBarcode({
          query: { printer_code: printerCode },
          body: { barcode: label.barcode, text: label.text ?? '', ...gateBody(label.context) },
        }),
      )
      if (!response?.data) break
      usedPrinter = response.data.printer_code
      sent++
    }
    if (sent > 0) {
      $q.notify({
        type: 'positive',
        message: `Štítky odeslány na ${usedPrinter} (${sent}/${labels.length})`,
      })
    }
    return sent
  }

  const printDocument = async (file: Blob, name = 'document.pdf', options?: PrintOptionsSchema) => {
    const printerCode = await pickPrinter('document')
    if (printerCode === null) return false
    const response = onResponse(
      await warehouseApiRoutesPrintersPrintDocument({
        query: { printer_code: printerCode, ...options },
        body: { file: new File([file], name, { type: 'application/pdf' }) },
      }),
    )
    if (response?.data) notifyQueued(response.data.printer_code)
    return !!response?.data
  }

  /** The server renders the record with its configured template and prints it */
  const printRecord = async (
    target: DocumentTarget,
    recordCode: string,
    options?: PrintOptionsSchema,
  ) => {
    const printerCode = await pickPrinter('document')
    if (printerCode === null) return false
    const response = onResponse(
      await warehouseApiRoutesPrintersPrintRecord({
        query: { printer_code: printerCode },
        body: { target, record_code: recordCode, options },
      }),
    )
    if (response?.data) notifyQueued(response.data.printer_code)
    return !!response?.data
  }

  /** Renders the record with its saved template and opens the PDF in a new tab */
  const openRecordPdf = async (target: DocumentTarget, recordCode: string) => {
    const pdf = onResponse(
      await warehouseApiRoutesDocumentTemplatesExportDocumentPdf({
        path: { target },
        body: { record_code: recordCode },
        parseAs: 'blob',
      }),
    )
    if (!pdf) return false
    const blobUrl = URL.createObjectURL(pdf as unknown as Blob)
    window.open(blobUrl, '_blank')
    setTimeout(() => URL.revokeObjectURL(blobUrl), 100)
    return true
  }

  /** One test label of a (draft) layout over an item of a real record, printed right away */
  const printTestLabel = async (
    target: LabelTarget,
    recordCode: string,
    itemIndex: number,
    layout: LabelLayoutSchema,
  ) => {
    const printerCode = await pickPrinter('zebra')
    if (printerCode === null) return false
    const response = onResponse(
      await warehouseApiRoutesLabelTemplatesTestPrintLabel({
        path: { target },
        query: { printer_code: printerCode },
        body: { record_code: recordCode, item_index: itemIndex, layout },
      }),
    )
    if (response?.data) notifyQueued(response.data.printer_code)
    return !!response?.data
  }

  return { printBarcode, printBarcodes, openRecordPdf, printDocument, printRecord, printTestLabel }
}
