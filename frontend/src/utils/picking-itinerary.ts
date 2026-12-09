import type { OutboundWarehouseOrderItemSchema } from '@/client'

export type ItinerarySort = 'line' | 'location'

type Row = Pick<
  OutboundWarehouseOrderItemSchema,
  'id' | 'index' | 'unavailable' | 'suggested_item' | 'warehouse_item'
>

const locationCode = (row: Row): string | null =>
  row.suggested_item?.location?.code ?? row.warehouse_item?.location?.code ?? null

/** Sort rows by parent order line (`line`) or by where to go (`location`, no location last). */
export const sortItinerary = <T extends Row>(rows: T[], sort: ItinerarySort): T[] =>
  [...rows].sort((a, b) => {
    if (sort === 'location') {
      const [ca, cb] = [locationCode(a), locationCode(b)]
      if (ca !== cb) {
        if (ca === null) return 1
        if (cb === null) return -1
        const cmp = ca.localeCompare(cb, undefined, { numeric: true })
        if (cmp !== 0) return cmp
      }
    }
    return a.index - b.index || a.id - b.id
  })

export const unavailableRows = <T extends Row>(rows: T[]): T[] => rows.filter((r) => r.unavailable)

export const hideUnavailableRows = <T extends Row>(rows: T[]): T[] =>
  rows.filter((r) => !r.unavailable)
