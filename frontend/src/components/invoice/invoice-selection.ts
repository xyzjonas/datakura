/** Invoices picked in a list for a bulk action. */
export type InvoiceSelection = {
  /** explicitly checked rows (possibly across pages) */
  codes: string[]
  /** every invoice matching the current filter, whatever the page */
  allFiltered: boolean
  /** checked invoices still awaiting confirmation (no DUZP), those can not be exported */
  unconfirmed: number
  /** number of invoices matching the current filter */
  total: number
}

export const emptyInvoiceSelection = (): InvoiceSelection => ({
  codes: [],
  allFiltered: false,
  unconfirmed: 0,
  total: 0,
})
