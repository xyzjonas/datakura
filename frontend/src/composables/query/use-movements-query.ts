import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

/** Filters of the warehouse movements list (all optional, combinable). */
export type MovementFilters = {
  range: { from: string | null; to: string | null }
  /** stock product code */
  product: string | null
  locationFrom: string | null
  locationTo: string | null
  /** batch barcode (partial match) */
  batch: string
  workerId: number | null
  /** inbound / outbound warehouse order code (partial match) */
  orderCode: string
  /** free text over product code / name */
  search: string
}

export const emptyMovementFilters = (): MovementFilters => ({
  range: { from: null, to: null },
  product: null,
  locationFrom: null,
  locationTo: null,
  batch: '',
  workerId: null,
  orderCode: '',
  search: '',
})

const first = (raw: unknown): string | null => {
  const value = Array.isArray(raw) ? raw[0] : raw
  return typeof value === 'string' && value ? value : null
}

const startOfDay = (day: string) => new Date(`${day}T00:00:00`).toISOString()
const endOfDay = (day: string) => new Date(`${day}T23:59:59.999`).toISOString()

export function useMovementsQuery() {
  const route = useRoute()
  const router = useRouter()

  const numeric = (key: string, fallback: number) => {
    const raw = Number(first(route.query[key]))
    return Number.isInteger(raw) && raw > 0 ? raw : fallback
  }

  const setQuery = (key: string, val: number) => {
    const query = { ...route.query }
    if (val) {
      query[key] = `${val}`
    } else {
      delete query[key]
    }
    router.push({ query })
  }

  const page = computed<number>({
    get: () => numeric('page', 1),
    set: (val) => setQuery('page', val),
  })

  const pageSize = computed<number>({
    get: () => numeric('page_size', 20),
    set: (val) => setQuery('page_size', val),
  })

  /** Filters persisted in the URL query; any change resets the page. */
  const filters = computed<MovementFilters>({
    get() {
      const worker = Number(first(route.query.worker))
      return {
        range: { from: first(route.query.from), to: first(route.query.to) },
        product: first(route.query.product),
        locationFrom: first(route.query.location_from),
        locationTo: first(route.query.location_to),
        batch: first(route.query.batch) ?? '',
        workerId: Number.isInteger(worker) && worker > 0 ? worker : null,
        orderCode: first(route.query.order) ?? '',
        search: first(route.query.search) ?? '',
      }
    },
    set(val) {
      const query = { ...route.query }
      delete query.page
      const entries: [string, string | null][] = [
        ['from', val.range.from],
        ['to', val.range.to],
        ['product', val.product],
        ['location_from', val.locationFrom],
        ['location_to', val.locationTo],
        ['batch', val.batch],
        ['worker', val.workerId === null ? null : `${val.workerId}`],
        ['order', val.orderCode],
        ['search', val.search],
      ]
      for (const [key, value] of entries) {
        if (value) {
          query[key] = value
        } else {
          delete query[key]
        }
      }
      router.push({ query })
    },
  })

  const hasFilters = computed(
    () => JSON.stringify(filters.value) !== JSON.stringify(emptyMovementFilters()),
  )

  /** The filters as query params of the list endpoint. */
  const filterParams = computed(() => {
    const f = filters.value
    return {
      from_date: f.range.from ? startOfDay(f.range.from) : undefined,
      to_date: f.range.to ? endOfDay(f.range.to) : undefined,
      stock_product_code: f.product ?? undefined,
      location_from_code: f.locationFrom ?? undefined,
      location_to_code: f.locationTo ?? undefined,
      batch_code: f.batch || undefined,
      worker_id: f.workerId ?? undefined,
      order_code: f.orderCode || undefined,
      search: f.search || undefined,
    }
  })

  const reset = () => {
    filters.value = emptyMovementFilters()
  }

  return { page, pageSize, filters, filterParams, hasFilters, reset }
}
