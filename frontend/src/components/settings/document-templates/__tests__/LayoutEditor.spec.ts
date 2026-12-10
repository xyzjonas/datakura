import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import type { DocumentCatalogSchema } from '@/client'
import LayoutEditor from '../LayoutEditor.vue'
import type { DocumentLayout } from '../types'

const layout = (): DocumentLayout =>
  ({
    header: {
      title: 'Doklad',
      title_multi: '',
      show_code_in_title: false,
      logo_top_right: false,
      left: [],
      middle: [],
      right: [],
      page_header: [],
    },
    supplier: { enabled: true, fields: [] },
    customer: { enabled: true, fields: [] },
    items: {
      enabled: true,
      columns: [],
      summaries: [],
      order_header: { enabled: false, fields: [], align: 'left' },
    },
    footer: { enabled: false, text: '' },
    pagination: { enabled: false, position: 'bottom-right' },
    page: {},
  }) as unknown as DocumentLayout

const catalog = (orderHeader: boolean): DocumentCatalogSchema => ({
  header_fields: [],
  supplier_fields: [],
  customer_fields: [],
  item_columns: [],
  summaries: [],
  fonts: [],
  order_header_fields: orderHeader ? [{ key: 'order_code', label: 'Objednávka' }] : [],
})

const mountEditor = (orderHeader: boolean) =>
  mount(LayoutEditor, {
    props: { modelValue: layout(), catalog: catalog(orderHeader) },
    global: {
      stubs: {
        LayoutBlock: { template: '<div><slot /></div>' },
        FieldListEditor: true,
        PartyBlockEditor: true,
        PageBlockEditor: true,
        FooterTextEditor: true,
        OrderHeaderEditor: { template: '<div data-test="order-header" />' },
        QSelect: true,
        QToggle: {
          props: ['modelValue'],
          emits: ['update:modelValue'],
          template: '<button @click="$emit(\'update:modelValue\', !modelValue)" />',
        },
        QInput: { template: '<input />' },
      },
    },
  })

describe('LayoutEditor', () => {
  it.each([
    [true, true],
    [false, false],
  ])('catalog with order header=%s -> second title and order header shown=%s', (offered, shown) => {
    const wrapper = mountEditor(offered)

    expect(wrapper.find('[data-test="order-header"]').exists()).toBe(shown)
    expect(wrapper.findAll('input')).toHaveLength(shown ? 2 : 1)
  })

  it('logo top right toggle writes into the layout', async () => {
    const wrapper = mountEditor(false)
    const toggle = wrapper.find('[data-test="header-logo-top-right"]')

    await toggle.trigger('click')

    expect(wrapper.props('modelValue').header.logo_top_right).toBe(true)
  })

  it('code in title toggle writes into the layout', async () => {
    const wrapper = mountEditor(false)

    await wrapper.find('[data-test="header-code-in-title"]').trigger('click')

    expect(wrapper.props('modelValue').header.show_code_in_title).toBe(true)
  })

  it('offers the page header (pages 2+) as a field list', () => {
    const wrapper = mountEditor(false)

    expect(wrapper.find('[data-test="page-header"]').exists()).toBe(true)
  })
})
