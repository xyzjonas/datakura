import type { CustomerSchema } from '@/client'
import { warehouseApiRoutesCustomerGetCustomer } from '@/client/sdk.gen'
import { useQueryProducts } from '@/composables/query/use-products-query'
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

/**
 * Customer filter persisted in the URL query (`customer=<code>`).
 * `customerFilter` is the resolved customer for the select, `customerCode` the query value.
 */
export function useCustomerFilter() {
  const router = useRouter()
  const { customerCode } = useQueryProducts()
  const customer = ref<CustomerSchema>()

  const resolve = async (code: string | null) => {
    if (!code) {
      customer.value = undefined
      return
    }
    if (customer.value?.code === code) {
      return
    }
    const response = await warehouseApiRoutesCustomerGetCustomer({ path: { customer_code: code } })
    // the query could have changed while loading
    if (customerCode.value !== code) {
      return
    }
    if (response.response?.ok && response.data?.data) {
      customer.value = response.data.data
      return
    }
    // unknown code - drop it silently, keep history clean
    customer.value = undefined
    const query = { ...router.currentRoute.value.query }
    delete query.customer
    router.replace({ query })
  }

  watch(customerCode, resolve, { immediate: true })

  const customerFilter = computed<CustomerSchema | undefined>({
    get: () => customer.value,
    set(val) {
      customer.value = val
      customerCode.value = val?.code ?? null
    },
  })

  return { customerCode, customerFilter }
}
