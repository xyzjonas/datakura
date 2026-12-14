import {
  warehouseApiRoutesAuthLoginUser,
  warehouseApiRoutesAuthLogoutUser,
  warehouseApiRoutesAuthWhoami,
  type AuthData,
} from '@/client'
import { configureApiClient } from '@/utils/api-client'
import { isNativePlatform } from '@/utils/api-base-url'
import { useLocalStorage } from '@vueuse/core'
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useApi } from './use-api'

/**
 * Guards against a 2xx response that is not the expected `{ data: AuthData }` body, e.g. the
 * APK's native HTTP layer dropping the `Content-Type` (the SDK then returns a raw stream).
 */
const hasAuthData = (body: unknown): body is { data: AuthData } => {
  const data = (body as { data?: Partial<AuthData> } | undefined | null)?.data
  return !!data && typeof data === 'object' && !!data.username && !!data.expiry_date
}

const loginVerified = ref(false) // check session only on 1st page loag
const expiryDate = ref<Date>()
const user = useLocalStorage<Partial<AuthData>>('session-user', {})
const accessToken = ref<string>()
const refreshToken = useLocalStorage('refresh-token', '')

export const useAuth = () => {
  const { onResponse } = useApi()

  const reset = () => {
    user.value = undefined
    accessToken.value = undefined
    refreshToken.value = undefined
    loginVerified.value = false
  }

  const signin = async (username: string, password: string): Promise<boolean> => {
    const res = await warehouseApiRoutesAuthLoginUser({
      parseAs: 'json', // do not rely on the Content-Type header (lost by CapacitorHttp)
      body: {
        username,
        password,
      },
    })

    reset()

    // 401 means a regular failed login
    if (res.response.status === 401) {
      reset()
      return false
    }

    // SUCCESS
    if (hasAuthData(res.data)) {
      user.value = res.data.data
      loginVerified.value = true
      expiryDate.value = new Date(res.data.data.expiry_date)
      // login rotates the CSRF token; the web app reloads, the APK has to fetch the new one
      if (isNativePlatform()) await configureApiClient()
      return true
    }

    // anything else than 401 is unexpected => show a notification
    onResponse(res)
    return false
  }

  const whoami = async () => {
    // do not rely on the Content-Type header (lost by CapacitorHttp)
    const result = await warehouseApiRoutesAuthWhoami({ parseAs: 'json' })
    const data = onResponse(result)
    if (data && !hasAuthData(data)) {
      // body is only still readable if the SDK skipped parsing (204 / Content-Length: 0)
      const rawBody = await result.response.text().catch((e: unknown) => `<unreadable: ${e}>`)
      console.error('whoami: unexpected response body', {
        status: result.response.status,
        url: result.response.url,
        headers: Object.fromEntries(result.response.headers.entries()),
        parsed: data,
        rawBody,
      })
      reset()
      throw new Error('Unexpected whoami response')
    }
    if (data) {
      user.value = data.data
      loginVerified.value = true
      expiryDate.value = new Date(data.data.expiry_date)
      return user.value
    }
    reset()
    return undefined
  }

  const router = useRouter()
  const signout = async () => {
    try {
      await warehouseApiRoutesAuthLogoutUser()

      reset()
    } finally {
      router.push({ name: 'login' })
    }
  }

  return {
    user,
    accessToken,
    loginVerified,
    expiryDate,
    signin,
    signout,
    whoami,
  }
}
