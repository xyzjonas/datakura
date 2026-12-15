import { App } from '@capacitor/app'
import type { PluginListenerHandle } from '@capacitor/core'
import { onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'

import { useDrawer } from '@/composables/use-drawer'
import { isNativePlatform } from '@/utils/api-base-url'

/** Quasar closes the topmost dialog on Escape - that also respects `persistent` dialogs. */
const closeOpenDialog = (): boolean => {
  if (!document.querySelector('.q-dialog')) return false
  document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', keyCode: 27 }))
  return true
}

/**
 * Wires the Android hardware/gesture back button to the app: closes an open dialog or the mobile
 * drawer first, then walks back in the router history and exits the app only on the first page.
 * No-op outside of the Capacitor APK.
 */
export const useNativeBackButton = () => {
  if (!isNativePlatform()) return

  const router = useRouter()
  const { mobileOpened } = useDrawer()

  let handle: PluginListenerHandle | undefined
  let unmounted = false

  void App.addListener('backButton', () => {
    if (closeOpenDialog()) return
    if (mobileOpened.value) {
      mobileOpened.value = false
      return
    }
    if (window.history.state?.back) {
      router.back()
      return
    }
    void App.exitApp()
  }).then((h) => {
    if (unmounted) void h.remove()
    else handle = h
  })

  onBeforeUnmount(() => {
    unmounted = true
    void handle?.remove()
  })
}
