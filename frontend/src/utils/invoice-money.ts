/**
 * Invoice arithmetic, mirror of apps/warehouse/core/invoice_money.py. Everything is handled
 * in integer cents so a sum can never drift from its rows. The server is the authority -
 * this is for live previews while a row is being edited.
 */

/** Integer cents, rounded half up (away from zero on negatives), immune to 2.675 * 100 traps. */
export const toCents = (value: number): number => {
  const scaled = Number((Math.abs(value) * 100).toPrecision(15))
  return Math.sign(value) * Math.round(scaled)
}

export const toAmount = (value: number): number =>
  Math.round(Number((value * 1e4).toPrecision(15))) / 1e4

export const formatCents = (cents: number): string => (cents / 100).toFixed(2)

/** Row total: the unit price is rounded to cents first, then the row. */
export const rowTotalCents = (amount: number, unitPrice: number): number =>
  toCents((toAmount(amount) * toCents(unitPrice)) / 100)

type PricedRow = { total_price: number; is_returned?: boolean }

/** Sum of the rounded rows, returned rows subtracted - in cents. */
export const sumCents = (rows: PricedRow[]): number =>
  rows.reduce((sum, row) => sum + (row.is_returned ? -1 : 1) * toCents(row.total_price), 0)

/**
 * Total with VAT in cents, Czech rule (as on the printed document and on the server):
 * VAT is applied to the net sum of the rows of each rate, not row by row.
 */
export const totalWithTaxCents = (rows: { cents: number; tax_rate: number }[]): number => {
  const netByRate = new Map<number, number>()
  for (const { cents, tax_rate } of rows) {
    netByRate.set(tax_rate, (netByRate.get(tax_rate) ?? 0) + cents)
  }
  let total = 0
  for (const [rate, net] of netByRate) {
    total += toCents((net * (1 + rate / 100)) / 100)
  }
  return total
}
