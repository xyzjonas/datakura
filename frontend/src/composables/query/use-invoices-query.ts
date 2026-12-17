import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

export type InvoicePaidState = 'unpaid' | 'paid' | 'overdue'

/** Paid-date filters of the invoice lists (all optional, combinable). */
export type InvoiceFilters = {
  paidRange: { from: string | null; to: string | null }
  paidState: InvoicePaidState | null
  /** accounting period, `YYYY-MM` */
  paidMonth: string | null
  paidYear: number | null
}

const PAID_STATES = new Set<string>(['unpaid', 'paid', 'overdue'])

const first = (raw: unknown): string | null => {
  const value = Array.isArray(raw) ? raw[0] : raw
  return typeof value === 'string' && value ? value : null
}

export function useInvoicesQuery() {
  const route = useRoute()
  const router = useRouter()

  const page = computed<number>({
    get() {
      const raw = route.query.page
      if (raw) {
        return +raw
      }
      return 1
    },
    set(val: number) {
      const query = { ...route.query }
      if (val) {
        query.page = `${val}`
      } else {
        delete query.page
      }
      router.push({ query })
    },
  })

  const pageSize = computed<number>({
    get() {
      const raw = route.query.page_size
      if (raw) {
        return +raw
      }
      return 20
    },
    set(val: number) {
      const query = { ...route.query }
      if (val) {
        query.page_size = `${val}`
      } else {
        delete query.page_size
      }
      router.push({ query })
    },
  })

  /** Filters persisted in the URL query; any change resets the page. */
  const filters = computed<InvoiceFilters>({
    get() {
      const state = first(route.query.paid_state)
      const year = Number(first(route.query.paid_year))
      return {
        paidRange: {
          from: first(route.query.paid_from),
          to: first(route.query.paid_to),
        },
        paidState: state && PAID_STATES.has(state) ? (state as InvoicePaidState) : null,
        paidMonth: first(route.query.paid_month),
        paidYear: Number.isInteger(year) && year > 0 ? year : null,
      }
    },
    set(val) {
      const query = { ...route.query }
      delete query.page
      const entries: [string, string | null][] = [
        ['paid_from', val.paidRange.from],
        ['paid_to', val.paidRange.to],
        ['paid_state', val.paidState],
        ['paid_month', val.paidMonth],
        ['paid_year', val.paidYear === null ? null : `${val.paidYear}`],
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

  /** The filters as query params of the list / export endpoints. */
  const filterParams = computed(() => {
    const f = filters.value
    return {
      paid_from: f.paidRange.from ?? undefined,
      paid_to: f.paidRange.to ?? undefined,
      paid_state: f.paidState ?? undefined,
      paid_month: f.paidMonth ?? undefined,
      paid_year: f.paidYear ?? undefined,
    }
  })

  return {
    page,
    pageSize,
    filters,
    filterParams,
  }
}
