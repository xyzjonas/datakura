import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import type { DocumentCatalogSchema } from '@/client'
import LayoutEditor from '../LayoutEditor.vue'
import type { DocumentLayout } from '../types'

const layout = (): DocumentLayout =>
  ({
    header: { title: 'Doklad', title_multi: '', left: [], middle: [], right: [] },
    supplier: { enabled: true, title: '', fields: [] },
    customer: { enabled: true, title: '', fields: [] },
    items: {
      enabled: true,
      columns: [],
      summaries: [],
      order_header: { enabled: false, fields: [] },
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
})
