import type { QTableProps } from 'quasar'
import { computed, watch, type Ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

type Pagination = NonNullable<QTableProps['pagination']>

/** q-table column name -> API `ordering` key */
export type SortFieldMap = Record<string, string>

/** Parse the first `ordering` token (`-created,code` -> created desc) into q-table terms. */
export function parseOrdering(
  ordering: string | undefined,
  fieldMap: SortFieldMap,
): { sortBy: string | null; descending: boolean } {
  const first = (ordering ?? '').split(',')[0]?.trim() ?? ''
  const descending = first.startsWith('-')
  const key = first.replace(/^-/, '')
  const sortBy = Object.keys(fieldMap).find((column) => fieldMap[column] === key) ?? null
  return sortBy ? { sortBy, descending } : { sortBy: null, descending: false }
}

/** q-table sort state -> API `ordering` value (`undefined` = default ordering). */
export function toOrdering(
  sortBy: string | null | undefined,
  descending: boolean | undefined,
  fieldMap: SortFieldMap,
): string | undefined {
  const key = sortBy ? fieldMap[sortBy] : undefined
  if (!key) {
    return undefined
  }
  return descending ? `-${key}` : key
}

/**
 * Server-side table sorting, kept in the URL query (`ordering`) next to page/page_size.
 *
 * Without arguments only the `ordering` query value is exposed (for fetchers).
 * With a field map + the q-table pagination model, `onRequest` reads the sort change
 * from a q-table `@request` and the pagination model is kept in sync with the URL.
 */
export function useTableSort(fieldMap: SortFieldMap = {}, pagination?: Ref<Pagination>) {
  const route = useRoute()
  const router = useRouter()

  const ordering = computed<string | undefined>({
    get() {
      const raw = route.query.ordering
      return raw ? `${raw}` : undefined
    },
    set(val) {
      const query = { ...route.query }
      // a different order - start from the first page again
      delete query.page
      if (val) {
        query.ordering = val
      } else {
        delete query.ordering
      }
      router.push({ query })
    },
  })

  const syncPagination = () => {
    if (!pagination) {
      return
    }
    const { sortBy, descending } = parseOrdering(ordering.value, fieldMap)
    pagination.value = { ...pagination.value, sortBy, descending }
  }
  syncPagination()
  watch(ordering, syncPagination)

  /**
   * Handle the sort part of a q-table `@request`.
   * Returns true if the sort changed (URL updated, page reset to 1) - the caller
   * should then stop; `watch(ordering, fetch)` loads the new data.
   */
  const onRequest = (requested: Pagination): boolean => {
    const next = toOrdering(requested.sortBy, requested.descending, fieldMap)
    if (next === ordering.value) {
      return false
    }
    if (pagination) {
      // before the route changes, so the route watchers don't refetch a second time
      pagination.value = { ...requested, page: 1 }
    }
    ordering.value = next
    return true
  }

  /** Mark the mapped columns as sortable. */
  const withSortable = <T extends { name: string }>(columns: T[]) =>
    columns.map((column) => (column.name in fieldMap ? { ...column, sortable: true } : column))

  return { ordering, onRequest, withSortable }
}
