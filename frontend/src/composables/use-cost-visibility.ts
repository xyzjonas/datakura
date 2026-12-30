import { computed } from 'vue'
import { isAdmin } from './use-auth'

/** Purchase prices, margins and discounts are visible to admins only (the API omits them otherwise). */
export const useCostVisibility = () => ({ canSeeCosts: computed(() => isAdmin.value) })
