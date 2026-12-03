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
      if (val) {
        query.include_all = '1'
      } else {
        delete query.include_all
      }
      router.push({ query })
    },
  })

  return {
    search,
    page,
    pageSize,
    productType,
    productGroup,
    stockProductCode,
    includeAll,
    hideManufacturing,
    customerCode,
  }
}
