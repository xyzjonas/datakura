import { warehouseApiRoutesAuthGetCsrf } from '@/client/sdk.gen'
import { isNativePlatform } from '@/utils/api-base-url'

export function getCsrfFromCookie(name?: string) {
  const cookieName = name ?? 'csrftoken'
  let cookieValue = null
  if (document.cookie && document.cookie !== '') {
    const cookies = document.cookie.split(';')
    for (let i = 0; i < cookies.length; i++) {
      const cookie = cookies[i].trim()
      // Does this cookie string begin with the name we want?
      if (cookie.substring(0, cookieName.length + 1) === cookieName + '=') {
        cookieValue = decodeURIComponent(cookie.substring(cookieName.length + 1))
        break
      }
    }
  }
  return cookieValue
}

function getFromMeta() {
  return document.querySelector('meta[name="csrf-token"]')?.getAttribute('content')
}

export const getCsrfToken = () => getFromMeta()

/** The APK has no SSR shell (no <meta> tag), the token has to be requested from the server. */
export async function fetchCsrfToken(): Promise<string | null> {
  const { data } = await warehouseApiRoutesAuthGetCsrf()
  return data?.data.token ?? null
}

/** Picks the token source: server endpoint (native), cookie (dev server) or SSR <meta> tag. */
export async function loadCsrfToken(): Promise<string | null> {
  if (isNativePlatform()) return fetchCsrfToken().catch(() => null)
  if (import.meta.env.MODE === 'development') return getCsrfFromCookie()
  return getCsrfToken() ?? null
}
