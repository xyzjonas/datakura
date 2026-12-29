import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

export function useQueryProducts() {
  const route = useRoute()
  const router = useRouter()

  const search = computed<string>({
    get() {
      const raw = route.query.search
      if (raw) {
        return `${raw}`
      }
      return ''
    },
    set(val: string) {
      const query = { ...route.query }
      if (val) {
        query.search = val
      } else {
        delete query.search
      }
      router.push({ query })
    },
  })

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

  /** Warehouse order lists: hide orders that belong to a manufacturing order. */
  const hideManufacturing = computed<boolean>({
    get() {
      return route.query.hide_manufacturing === '1'
    },
    set(val: boolean) {
      const query = { ...route.query }
      // a different result set - start from the first page again
      delete query.page
      if (val) {
        query.hide_manufacturing = '1'
      } else {
        delete query.hide_manufacturing
      }
      router.push({ query })
    },
  })

  const customerCode = computed<string | null>({
    get() {
      const raw = route.query.customer
      if (raw) {
        return `${raw}`
      }
      return null
    },
    set(val: string | null) {
      const query = { ...route.query }
      // a different result set - start from the first page again
      delete query.page
      if (val) {
        query.customer = val
      } else {
        delete query.customer
      }
      router.push({ query })
    },
  })

  const productType = computed<string | null>({
    get() {
      const raw = route.query.product_type
      if (raw) {
        return `${raw}`
      }
      return null
    },
    set(val: string | null) {
      const query = { ...route.query }
      if (val) {
        query.product_type = val
      } else {
        delete query.product_type
      }
      router.push({ query })
    },
  })

  const productGroup = computed<string | null>({
    get() {
      const raw = route.query.product_group
      if (raw) {
        return `${raw}`
      }
      return null
    },
    set(val: string | null) {
      const query = { ...route.query }
      if (val) {
        query.product_group = val
      } else {
        delete query.product_group
      }
      router.push({ query })
    },
  })

  const stockProductCode = computed<string | null>({
    get() {
      const raw = route.query.stock_product_code
      if (raw) {
        return `${raw}`
      }
      return null
    },
    set(val: string | null) {
      const query = { ...route.query }
      if (val) {
        query.stock_product_code = val
      } else {
        delete query.stock_product_code
      }
      router.push({ query })
    },
  })

  const includeAll = computed<boolean>({
    get() {
      return route.query.include_all === '1'
    },
    set(val: boolean) {
      const query = { ...route.query }
      // a different result set - start from the first page again
      delete query.page
      if (val) {
        query.include_all = '1'
      } else {
        delete query.include_all
      }
      router.push({ query })
    },
  })

  const showCompleted = computed<boolean>({
    get() {
      return route.query.show_completed === '1'
    },
    set(val: boolean) {
      const query = { ...route.query }
      // a different result set - start from the first page again
      delete query.page
      if (val) {
        query.show_completed = '1'
      } else {
        delete query.show_completed
      }
      router.push({ query })
    },
  })

  /** Outbound orders: invoice state filter (`with_invoice` | `without_invoice`, null = all). */
  const invoiceState = computed<'with_invoice' | 'without_invoice' | null>({
    get() {
      const raw = route.query.invoice_state
      return raw === 'with_invoice' || raw === 'without_invoice' ? raw : null
    },
    set(val) {
      const query = { ...route.query }
      delete query.page
      if (val) {
        query.invoice_state = val
      } else {
        delete query.invoice_state
      }
      router.push({ query })
    },
  })

  /** Outbound orders: shipped date range (`YYYY-MM-DD`), `null` bounds = open ended / all time. */
  const shippedRange = computed<{ from: string | null; to: string | null }>({
    get() {
      const { shipped_from: from, shipped_to: to } = route.query
      return { from: from ? `${from}` : null, to: to ? `${to}` : null }
    },
    set(val) {
      const query = { ...route.query }
      delete query.page
      for (const [key, value] of [
        ['shipped_from', val.from],
        ['shipped_to', val.to],
      ] as const) {
        if (value) {
          query[key] = value
        } else {
          delete query[key]
        }
      }
      // an explicit choice (even "all time") replaces the default range
      query.shipped_set = '1'
      router.push({ query })
    },
  })

  /** True once the user (or the default) has decided on the shipped range. */
  const shippedRangeTouched = computed<boolean>(() => route.query.shipped_set === '1')

  return {
    invoiceState,
    shippedRange,
    shippedRangeTouched,
    search,
    page,
    pageSize,
    productType,
    productGroup,
    stockProductCode,
    includeAll,
    showCompleted,
    hideManufacturing,
    customerCode,
  }
}
