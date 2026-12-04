import { useLocalStorage } from '@vueuse/core'

const scannerMode = useLocalStorage('app-setting-scanner-mode', false)
/** Hides all margin / markup / profit figures (e.g. when a customer is looking at the screen). */
const incognitoMode = useLocalStorage('app-setting-incognito-mode', false)

export function useAppSettings() {
  return { scannerMode, incognitoMode }
}
