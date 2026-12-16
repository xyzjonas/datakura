import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import IncludeAllToggle from '../IncludeAllToggle.vue'

installQuasarPlugin()

describe('IncludeAllToggle', () => {
  it('shows the label', () => {
    const wrapper = mount(IncludeAllToggle, { props: { modelValue: false } })
    expect(wrapper.text()).toContain('Zobrazit vše')
  })

  it.each([
    [false, true],
    [true, false],
  ])('toggling from %s emits %s', async (initial, expected) => {
    const wrapper = mount(IncludeAllToggle, { props: { modelValue: initial } })
    await wrapper.find('[data-test="include-all"]').trigger('click')
    expect(wrapper.emitted('update:modelValue')).toEqual([[expected]])
  })
})
