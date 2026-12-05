import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import ItemPill from '../ItemPill.vue'

installQuasarPlugin()

describe('ItemPill', () => {
  it.each([
    ['neutral', 'bg-[#f1f5f9]'],
    ['outline', 'border'],
    ['info', 'bg-[#dbeafe]'],
    ['danger', 'bg-[#fee2e2]'],
    ['warning', 'bg-[#fef3c7]'],
  ] as const)('renders %s variant', (variant, cls) => {
    const w = mount(ItemPill, { props: { variant }, slots: { default: 'x' } })
    expect(w.classes()).toContain(cls)
    expect(w.classes()).toEqual(expect.arrayContaining(['h-6', 'rounded-full']))
  })

  it('defaults to neutral and renders icon only when given', () => {
    const plain = mount(ItemPill, { slots: { default: 'x' } })
    expect(plain.classes()).toContain('bg-[#f1f5f9]')
    expect(plain.findComponent({ name: 'QIcon' }).exists()).toBe(false)
    const withIcon = mount(ItemPill, { props: { icon: 'sym_o_warning' }, slots: { default: 'x' } })
    expect(withIcon.findComponent({ name: 'QIcon' }).exists()).toBe(true)
  })
})
