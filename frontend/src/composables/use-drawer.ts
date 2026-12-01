import { useLocalStorage } from '@vueuse/core'
import { ref } from 'vue'

const isOpened = useLocalStorage('main-layout-drawer-opened', true)
// the scanner layout shows the drawer as an overlay, closed by default and not remembered
const mobileOpened = ref(false)

export const useDrawer = () => {
  const open = () => {
    isOpened.value = true
  }

  const close = () => {
    isOpened.value = false
  }

  const toggle = () => {
    isOpened.value = !isOpened.value
  }

  return {
    isOpened,
    mobileOpened,
    open,
    close,
    toggle,
  }
}
