import { warehouseApiRoutesWarehouseFindCode, type CodeMatchSchema } from '@/client'
import { detailRoute } from '@/constants/code-entity'
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useApi } from './use-api'

export type CodeFindOutcome = 'navigated' | 'ambiguous' | 'not-found' | 'failed' | 'customer'

/**
 * Resolve a scanned / typed code. A single entity with its own page is opened right away;
 * anything else (nothing, several, or an entity without a page) is left to the caller.
 */
export function useCodeFinder() {
  const { onResponse } = useApi()
  const router = useRouter()
  const loading = ref(false)
  const matches = ref<CodeMatchSchema[]>([])
  /** the customer found, when `offerCustomer` asked to not open them right away */
  const customerMatch = ref<CodeMatchSchema | null>(null)

  const find = async (
    code: string,
    options: { offerCustomer?: boolean } = {},
  ): Promise<CodeFindOutcome> => {
    loading.value = true
    matches.value = []
    customerMatch.value = null
    try {
      const response = await warehouseApiRoutesWarehouseFindCode({ query: { code } })
      const data = onResponse(response)?.data
      if (!data) return 'failed'
      if (data.matches.length === 0) return 'not-found'

      const [only] = data.matches
      if (options.offerCustomer && data.matches.length === 1 && only!.entity_type === 'customer') {
        customerMatch.value = only!
        return 'customer'
      }
      const route = data.matches.length === 1 ? detailRoute(only!) : null
      if (route) {
        await router.push(route)
        return 'navigated'
      }
      matches.value = data.matches
      return 'ambiguous'
    } catch {
      return 'failed'
    } finally {
      loading.value = false
    }
  }

  return { find, loading, matches, customerMatch }
}
