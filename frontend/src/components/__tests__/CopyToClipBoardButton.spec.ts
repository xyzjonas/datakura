import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import CopyToClipBoardButton from '../CopyToClipBoardButton.vue'

const mocks = vi.hoisted(() => ({ copy: vi.fn() }))

vi.mock('@/composables/use-quasar-clipboard', () => ({
  useQuasarClipboard: () => ({ copy: mocks.copy }),
}))

describe('CopyToClipBoardButton', () => {
  it('copies the given text on click', async () => {
    const wrapper = mount(CopyToClipBoardButton, {
      props: { text: '8590001234567' },
      global: { stubs: { 'q-btn': { template: '<button @click="$emit(\'click\')" />' } } },
    })

    await wrapper.find('button').trigger('click')

    expect(mocks.copy).toHaveBeenCalledWith('8590001234567')
  })
})
