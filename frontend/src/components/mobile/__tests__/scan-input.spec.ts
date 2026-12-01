import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import ScanInput from '../ScanInput.vue'

installQuasarPlugin()

const input = (wrapper: ReturnType<typeof mount>) => wrapper.find('input')

describe('ScanInput', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  it('emits the trimmed code on Enter and clears itself', async () => {
    const wrapper = mount(ScanInput)
    await input(wrapper).setValue('  ABC123 ')
    await input(wrapper).trigger('keydown.enter')

    expect(wrapper.emitted('scan')).toEqual([['ABC123']])
    expect(input(wrapper).element.value).toBe('')
  })

  it('ignores an empty scan', async () => {
    const wrapper = mount(ScanInput)
    await input(wrapper).setValue('   ')
    await input(wrapper).trigger('keydown.enter')
    expect(wrapper.emitted('scan')).toBeUndefined()
  })

  it('submits after the debounce for scanners without an Enter suffix', async () => {
    const wrapper = mount(ScanInput, { props: { debounce: 300 } })
    await input(wrapper).setValue('ABC')
    vi.advanceTimersByTime(299)
    expect(wrapper.emitted('scan')).toBeUndefined()
    vi.advanceTimersByTime(2)
    expect(wrapper.emitted('scan')).toEqual([['ABC']])
  })

  it('does not auto-submit while typing manually (keyboard mode)', async () => {
    const wrapper = mount(ScanInput, { props: { debounce: 300 } })
    await wrapper.find('[data-test="scan-keyboard-toggle"]').trigger('click')
    await input(wrapper).setValue('AB')
    vi.advanceTimersByTime(1000)
    expect(wrapper.emitted('scan')).toBeUndefined()
  })

  it('suppresses the soft keyboard unless manual entry is enabled', async () => {
    const wrapper = mount(ScanInput)
    expect(input(wrapper).attributes('inputmode')).toBe('none')
    await wrapper.find('[data-test="scan-keyboard-toggle"]').trigger('click')
    expect(input(wrapper).attributes('inputmode')).toBe('text')
  })

  it('shows the error and clears it as soon as the next scan starts', async () => {
    const wrapper = mount(ScanInput, {
      props: {
        error: 'Špatný produkt',
        'onUpdate:error': (v: string | null) => wrapper.setProps({ error: v }),
      },
    })
    expect(wrapper.find('[data-test="scan-error"]').text()).toContain('Špatný produkt')

    await input(wrapper).setValue('X')
    expect(wrapper.find('[data-test="scan-error"]').exists()).toBe(false)
  })
})
