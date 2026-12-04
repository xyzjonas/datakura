export type OrderKind = 'inbound' | 'outbound'
export type ItemBucket = 'pending' | 'done'

const GENERIC = 'Žádné položky'

const LABELS: Record<OrderKind, Record<ItemBucket, string>> = {
  inbound: { pending: 'Žádné položky k naskladnění', done: 'Žádné hotové položky' },
  outbound: { pending: 'Žádné položky k vychystání', done: 'Žádné přiřazené položky' },
}

/** Bucket when exactly one filter is on, otherwise undefined (generic label). */
export const activeBucket = (showPending: boolean, showDone: boolean): ItemBucket | undefined =>
  showPending === showDone ? undefined : showPending ? 'pending' : 'done'

/** Placeholder text for an empty items list; generic for an order without any items. */
export const emptyItemsLabel = (
  kind: OrderKind,
  bucket: ItemBucket | undefined,
  hasItems: boolean,
): string => (hasItems && bucket ? LABELS[kind][bucket] : GENERIC)
