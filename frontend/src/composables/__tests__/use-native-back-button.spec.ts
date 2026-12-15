import { mount } from '@vue/test-utils'
import { defineComponent } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useDrawer } from '../use-drawer'
import { useNativeBackButton } from '../use-native-back-button'

const mocks = vi.hoisted(() => ({
  native: true,
  listener: undefined as undefined | (() => void),
  remove: vi.fn(),
  addListener: vi.fn(),
  exitApp: vi.fn(),
  back: vi.fn(),
}))

vi.mock('@capacitor/app', () => ({
  App: { addListener: mocks.addListener, exitApp: mocks.exitApp },
}))
vi.mock('@/utils/api-base-url', () => ({ isNativePlatform: () => mocks.native }))
vi.mock('vue-router', () => ({ useRouter: () => ({ back: mocks.back }) }))

const mountComposable = () =>
  mount(defineComponent({ setup: () => useNativeBackButton(), template: '<div />' }))

const pressBack = () => mocks.listener?.()

describe('useNativeBackButton', () => {
  const escapes: KeyboardEvent[] = []
  const onKey = (e: Event) => escapes.push(e as KeyboardEvent)

  beforeEach(() => {
    mocks.native = true
    mocks.listener = undefined
    mocks.remove.mockReset()
    mocks.back.mockReset()
    mocks.exitApp.mockReset()
    mocks.addListener.mockReset()
    mocks.addListener.mockImplementation((_event: string, fn: () => void) => {
      mocks.listener = fn
      return Promise.resolve({ remove: mocks.remove })
    })
    escapes.length = 0
    document.addEventListener('keydown', onKey)
    window.history.replaceState(null, '')
    useDrawer().mobileOpened.value = false
  })

  afterEach(() => {
    document.removeEventListener('keydown', onKey)
    document.body.innerHTML = ''
  })

  it('does nothing outside of the native app', () => {
    mocks.native = false
    mountComposable()
    expect(mocks.addListener).not.toHaveBeenCalled()
  })

  it('goes back in the router history when there is one', () => {
    window.history.replaceState({ back: '/products' }, '')
    mountComposable()
    pressBack()
    expect(mocks.back).toHaveBeenCalledOnce()
    expect(mocks.exitApp).not.toHaveBeenCalled()
  })

  it.each([null, { back: null }, {}])('exits the app without history (state %j)', (state) => {
    window.history.replaceState(state, '')
    mountComposable()
    pressBack()
    expect(mocks.exitApp).toHaveBeenCalledOnce()
    expect(mocks.back).not.toHaveBeenCalled()
  })

  it('closes an open dialog first and does not navigate', () => {
    window.history.replaceState({ back: '/products' }, '')
    document.body.innerHTML = '<div class="q-dialog"></div>'
    mountComposable()
    pressBack()
    expect(escapes).toHaveLength(1)
    expect(escapes[0].key).toBe('Escape')
    expect(mocks.back).not.toHaveBeenCalled()
    expect(mocks.exitApp).not.toHaveBeenCalled()
  })

  it('closes the mobile drawer before navigating', () => {
    window.history.replaceState({ back: '/products' }, '')
    useDrawer().mobileOpened.value = true
    mountComposable()
    pressBack()
    expect(useDrawer().mobileOpened.value).toBe(false)
    expect(mocks.back).not.toHaveBeenCalled()
    expect(mocks.exitApp).not.toHaveBeenCalled()
  })

  it('removes the listener on unmount', async () => {
    const wrapper = mountComposable()
    await Promise.resolve()
    wrapper.unmount()
    expect(mocks.remove).toHaveBeenCalledOnce()
  })

  it('removes the listener when unmounted before registration resolved', async () => {
    const wrapper = mountComposable()
    wrapper.unmount()
    await Promise.resolve()
    await Promise.resolve()
    expect(mocks.remove).toHaveBeenCalledOnce()
  })
})
