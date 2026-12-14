import { Capacitor } from '@capacitor/core'

export const API_BASE_URL_STORAGE_KEY = 'api-base-url'

/** True only inside the Capacitor APK - the web build always talks to its own origin. */
export const isNativePlatform = () => Capacitor.isNativePlatform()

/**
 * Cleans up user input: trims, defaults to `http://` (LAN servers rarely have certificates),
 * drops trailing slashes/paths. Returns `null` for anything that is not a valid http(s) URL.
 */
export function normalizeBaseUrl(raw: string | null | undefined): string | null {
  const value = (raw ?? '').trim()
  if (!value) return null
  const withScheme = /^[a-z][a-z0-9+.-]*:\/\//i.test(value) ? value : `http://${value}`
  try {
    const url = new URL(withScheme)
    if (url.protocol !== 'http:' && url.protocol !== 'https:') return null
    if (!url.hostname) return null
    return url.origin
  } catch {
    return null
  }
}

/** Stored (runtime) URL wins over the build-time default; empty string = same origin. */
export function getApiBaseUrl(): string {
  if (!isNativePlatform()) return ''
  const stored = normalizeBaseUrl(localStorage.getItem(API_BASE_URL_STORAGE_KEY))
  return stored ?? normalizeBaseUrl(import.meta.env.VITE_API_BASE_URL) ?? ''
}

export function setApiBaseUrl(url: string) {
  localStorage.setItem(API_BASE_URL_STORAGE_KEY, url)
}

/** Resolves a server-relative path (`/media/...`) against the base URL - a no-op on the web. */
export function resolveUrl<T extends string | null | undefined>(path: T): T {
  if (!path || !path.startsWith('/') || path.startsWith('//')) return path
  return `${getApiBaseUrl()}${path}` as T
}
