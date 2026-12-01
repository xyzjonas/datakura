import { mount } from '@vue/test-utils'
import { defineComponent, ref } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useUnsavedChangesGuard } from '../use-unsaved-changes-guard'

const mocks = vi.hoisted(() => ({
  guard: undefined as undefined | (() => unknown),
  remove: vi.fn(),
  answer: 'ok' as 'ok' | 'cancel',
  dialog: vi.fn(),
}))

vi.mock('vue-router', () => ({
  useRouter: () => ({
    beforeEach: (fn: () => unknown) => {
      mocks.guard = fn
      return mocks.remove
    },
  }),
}))

vi.mock('quasar', async (importOriginal) => ({
  ...(await importOriginal<typeof import('quasar')>()),
  useQuasar: () => ({ dialog: mocks.dialog }),
}))

const mounted: { unmount: () => void }[] = []

const setup = (dirty: boolean) => {
  const isDirty = ref(dirty)
  const wrapper = mount(
    defineComponent({
      setup() {
        useUnsavedChangesGuard(isDirty)
        return () => null
      },
    }),
  )
  mounted.push(wrapper)
  return { isDirty, wrapper }
}

const fireUnload = () => {
  const event = new Event('beforeunload', { cancelable: true })
  window.dispatchEvent(event)
  return event
}

describe('useUnsavedChangesGuard', () => {
  afterEach(() => {
    mounted.splice(0).forEach((w) => w.unmount())
  })

  beforeEach(() => {
    mocks.guard = undefined
    mocks.remove.mockReset()
    mocks.dialog.mockReset().mockImplementation(() => {
      const chain = {
        onOk: (fn: () => void) => (mocks.answer === 'ok' && fn(), chain),
        onCancel: (fn: () => void) => (mocks.answer === 'cancel' && fn(), chain),
        onDismiss: () => chain,
      }
      return chain
    })
  })

  it('lets navigation through without a prompt when clean', async () => {
    setup(false)
    expect(await mocks.guard!()).toBe(true)
    expect(mocks.dialog).not.toHaveBeenCalled()
  })

  it.each([
    ['ok', true],
    ['cancel', false],
  ] as const)('asks before navigating away when dirty (%s -> %s)', async (answer, expected) => {
    mocks.answer = answer
    setup(true)
    expect(await mocks.guard!()).toBe(expected)
    expect(mocks.dialog).toHaveBeenCalledOnce()
  })

  it('reacts to the dirty flag changing', async () => {
    const { isDirty } = setup(true)
    isDirty.value = false
    expect(await mocks.guard!()).toBe(true)
    expect(mocks.dialog).not.toHaveBeenCalled()
  })

  it.each([
    [true, true],
    [false, false],
  ])('blocks tab close only when dirty (dirty=%s)', (dirty, prevented) => {
    setup(dirty)
    expect(fireUnload().defaultPrevented).toBe(prevented)
  })

  it('removes both guards on unmount', () => {
    const { wrapper } = setup(true)
    wrapper.unmount()
    expect(mocks.remove).toHaveBeenCalledOnce()
    expect(fireUnload().defaultPrevented).toBe(false)
  })
})
