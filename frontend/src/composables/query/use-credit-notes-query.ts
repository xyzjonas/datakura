import { computed, type WritableComputedRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'

export type CreditNoteStateFilter = 'waiting_for_confirmation' | 'confirmed' | 'rejected'
export type CreditNoteYearOf = 'confirmed' | 'created'

const STATES: CreditNoteStateFilter[] = ['waiting_for_confirmation', 'confirmed', 'rejected']

/** Filters, search, paging of the credit note list - all kept in the URL query. */
export function useCreditNotesQuery() {
  const route = useRoute()
  const router = useRouter()

  const param = <T>(
    name: string,
    parse: (raw: string) => T | undefined,
    empty: T,
    opts: { resetPage?: boolean } = { resetPage: true },
  ): WritableComputedRef<T> =>
    computed<T>({
      get() {
        const raw = route.query[name]
        return typeof raw === 'string' && raw ? (parse(raw) ?? empty) : empty
      },
      set(value) {
        const query = { ...route.query }
        if (opts.resetPage) {
          delete query.page
        }
        if (value === empty || value === '' || value === null || value === undefined) {
          delete query[name]
        } else {
          query[name] = `${value}`
        }
        router.push({ query })
      },
    })

  const page = param<number>('page', (raw) => +raw || undefined, 1, { resetPage: false })
  const pageSize = param<number>('page_size', (raw) => +raw || undefined, 20, { resetPage: false })
  const search = param<string>('search', (raw) => raw, '')
  const state = param<CreditNoteStateFilter | null>(
    'state',
    (raw) => STATES.find((s) => s === raw),
    null,
  )
  const year = param<number | null>('year', (raw) => +raw || undefined, null)
  const yearOf = param<CreditNoteYearOf>(
    'year_of',
    (raw) => (raw === 'created' ? 'created' : 'confirmed'),
    'confirmed',
  )
  const confirmedFrom = param<string | null>('confirmed_from', (raw) => raw, null)
  const confirmedTo = param<string | null>('confirmed_to', (raw) => raw, null)

  return { page, pageSize, search, state, year, yearOf, confirmedFrom, confirmedTo }
}
