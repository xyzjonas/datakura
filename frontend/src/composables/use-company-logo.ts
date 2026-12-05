import { warehouseApiRoutesSettingsGetGlobalSettings } from '@/client/sdk.gen'
import { ref } from 'vue'

// shared by the app header and the settings page, so changes show up without a reload
const logoUrl = ref<string | null>(null)
/** False until the first settings request has resolved - lets the header avoid a flicker. */
const loaded = ref(false)

const refresh = async () => {
  try {
    const response = await warehouseApiRoutesSettingsGetGlobalSettings()
    if (response.data) logoUrl.value = response.data.data.logo_url ?? null
  } catch {
    // the header simply keeps the default mark
  } finally {
    loaded.value = true
  }
}

const ensureLoaded = async () => {
  if (!loaded.value) await refresh()
}

export function useCompanyLogo() {
  return { logoUrl, loaded, refresh, ensureLoaded }
}
