import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import MobileAmountInput from '../MobileAmountInput.vue'

installQuasarPlugin()

const mountWith = (modelValue: number | null, props: Record<string, unknown> = {}) => {
  const wrapper = mount(MobileAmountInput, {
    props: {
      modelValue,
      'onUpdate:modelValue': (v: number | null) => wrapper.setProps({ modelValue: v }),
      ...props,
    },
  })
  return wrapper
}

describe('MobileAmountInput', () => {
  it.each([
    [0, undefined, 'Množství musí být kladné'],
    [-3, undefined, 'Množství musí být kladné'],
    [11, 10, 'Maximálně 10'],
    [5, 10, undefined],
    [10, 10, undefined],
  ])('value %s with max %s -> message %s', (value, max, message) => {
    const wrapper = mountWith(value, { max })
    const error = wrapper.find('[data-test="amount-error"]')
    if (message) expect(error.text()).toBe(message)
    else expect(error.exists()).toBe(false)
  })

  it('does not nag before anything is entered', () => {
    expect(mountWith(null, { max: 5 }).find('[data-test="amount-error"]').exists()).toBe(false)
  })

  it('+/- change by the step and stay inside the bounds', async () => {
    const wrapper = mountWith(1, { max: 2, min: 0, step: 1 })
    await wrapper.find('[data-test="amount-plus"]').trigger('click')
    expect(wrapper.props('modelValue')).toBe(2)
    expect(wrapper.find('[data-test="amount-plus"]').attributes('disabled')).toBeDefined()

    await wrapper.find('[data-test="amount-minus"]').trigger('click')
    await wrapper.find('[data-test="amount-minus"]').trigger('click')
    expect(wrapper.props('modelValue')).toBe(0)
    expect(wrapper.find('[data-test="amount-minus"]').attributes('disabled')).toBeDefined()
  })

  it('avoids floating point noise with decimal steps', async () => {
    const wrapper = mountWith(0.1, { step: 0.2 })
    await wrapper.find('[data-test="amount-plus"]').trigger('click')
    expect(wrapper.props('modelValue')).toBe(0.3)
  })

  it('offers one tap shortcuts for the needed and the maximum amount', async () => {
    const wrapper = mountWith(1, { max: 8, suggested: 5 })
    await wrapper.find('[data-test="amount-suggested"]').trigger('click')
    expect(wrapper.props('modelValue')).toBe(5)
    await wrapper.find('[data-test="amount-max"]').trigger('click')
    expect(wrapper.props('modelValue')).toBe(8)
  })
})

describe('MobileAmountInput allow-min', () => {
  it.each([
    [false, 'Množství musí být kladné'],
    [true, undefined],
  ])('allowMin=%s with 0 at the minimum', (allowMin, message) => {
    const w = mount(MobileAmountInput, { props: { modelValue: 0, min: 0, allowMin } })
    const text = w.find('[data-test="amount-error"]')
    expect(text.exists()).toBe(message !== undefined)
    if (message) expect(text.text()).toBe(message)
  })
})
