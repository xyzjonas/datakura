/** Invoices picked in a list for a bulk action. */
export type InvoiceSelection = {
  /** explicitly checked rows (possibly across pages) */
  codes: string[]
  /** every invoice matching the current filter, whatever the page */
  allFiltered: boolean
  /** number of invoices matching the current filter */
  total: number
}

export const emptyInvoiceSelection = (): InvoiceSelection => ({
  codes: [],
  allFiltered: false,
  total: 0,
})
