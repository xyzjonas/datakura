import { warehouseApiRoutesSettingsGetGlobalSettings } from '@/client'
import { computed, ref } from 'vue'

// shared by the whole app, same idea as use-minimum-profit: the settings page feeds it after
// saving, the inbound order screens load it when they need it
const sellingPriceCoefficient = ref(0)

export const setSellingPriceCoefficient = (value: number) => {
  sellingPriceCoefficient.value = value
}

export const loadSellingPriceCoefficient = async () => {
  const response = await warehouseApiRoutesSettingsGetGlobalSettings()
  if (response.data) {
    sellingPriceCoefficient.value = response.data.data.selling_price_coefficient
  }
}

/** Purchase price * coefficient = suggested selling price, 0 = not configured. */
export const useSellingPriceCoefficient = () => ({
  sellingPriceCoefficient,
  enabled: computed(() => sellingPriceCoefficient.value > 0),
})
