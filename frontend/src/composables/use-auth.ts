import {
  warehouseApiRoutesAuthLoginUser,
  warehouseApiRoutesAuthLogoutUser,
  warehouseApiRoutesAuthWhoami,
  type AuthData,
} from '@/client'
import { configureApiClient } from '@/utils/api-client'
import { isNativePlatform } from '@/utils/api-base-url'
import { useLocalStorage } from '@vueuse/core'
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useApi } from './use-api'

const loginVerified = ref(false) // check session only on 1st page loag
const expiryDate = ref<Date>()
const user = useLocalStorage<Partial<AuthData>>('session-user', {})
const accessToken = ref<string>()
const refreshToken = useLocalStorage('refresh-token', '')

/** Admin = superuser or staff (the backend reports both as group `admin` / `superuser`). */
export const isAdmin = computed(
  () =>
    !!user.value?.is_superuser || user.value?.group === 'admin' || user.value?.group === 'superuser',
)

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
    if (res.data?.data?.username) {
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
    const result = await warehouseApiRoutesAuthWhoami()
    const data = onResponse(result)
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
    isAdmin,
    accessToken,
    loginVerified,
    expiryDate,
    signin,
    signout,
    whoami,
  }
}
