/**
 * Selling price suggested for a purchase price: purchase price * coefficient, rounded to cents.
 * Null when there is nothing to suggest (no coefficient configured / no purchase price).
 */
export const suggestSellingPrice = (
  purchasePrice: number,
  coefficient: number | null | undefined,
): number | null => {
  if (!coefficient || coefficient <= 0 || !Number.isFinite(purchasePrice) || purchasePrice <= 0) {
    return null
  }
  return Math.round((purchasePrice * coefficient + Number.EPSILON) * 100) / 100
}
