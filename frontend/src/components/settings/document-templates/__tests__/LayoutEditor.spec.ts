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
      logo_left: false,
      title_border: false,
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
      tax_summary: false,
    },
    ship_to: { enabled: false },
    footer: { enabled: false, text: '' },
    pagination: { enabled: false, position: 'bottom-right' },
    page: { signature: null },
    when_where: { enabled: true, place: '', align: 'left' },
    report: { left: [], middle: [], right: [] },
    signature: { enabled: true, signee: '' },
    text_top: { enabled: true, text: '', align: 'left' },
    text_bottom: { enabled: true, text: '', align: 'left' },
  }) as unknown as DocumentLayout

const catalog = (
  orderHeader: boolean,
  report = false,
  conformity = false,
  taxSummary = false,
  shipTo = false,
): DocumentCatalogSchema => ({
  header_fields: [],
  supplier_fields: [],
  customer_fields: [],
  item_columns: [],
  summaries: [],
  fonts: [],
  has_tax_summary: taxSummary,
  has_ship_to: shipTo,
  order_header_fields: orderHeader ? [{ key: 'order_code', label: 'Objednávka' }] : [],
  report_fields: report ? [{ key: 'part_number', label: 'Číslo dílu' }] : [],
  text_placeholders: conformity ? [{ key: 'issue_notes', label: 'Seznam výdejek' }] : [],
})

const mountEditor = (
  orderHeader: boolean,
  report = false,
  conformity = false,
  taxSummary = false,
  shipTo = false,
) =>
  mount(LayoutEditor, {
    props: {
      modelValue: layout(),
      catalog: catalog(orderHeader, report, conformity, taxSummary, shipTo),
    },
    global: {
      stubs: {
        LayoutBlock: {
          props: ['enabled'],
          emits: ['update:enabled'],
          template:
            '<div><button data-test="block-enabled" @click="$emit(\'update:enabled\', !enabled)" /><slot /></div>',
        },
        FieldListEditor: true,
        PartyBlockEditor: { template: '<div data-test="party" />' },
        SectionFieldsEditor: true,
        WhenWhereEditor: { template: '<div data-test="when-where" />' },
        ReportBlockEditor: { template: '<div data-test="report" />' },
        SignatureEditor: { template: '<div data-test="signature" />' },
        TextBlockEditor: { template: '<div data-test="text-block" />' },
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

  it.each([
    [true, true],
    [false, false],
  ])('catalog with tax summary=%s -> toggle shown=%s', (offered, shown) => {
    const wrapper = mountEditor(false, false, false, offered)

    expect(wrapper.find('[data-test="items-tax-summary"]').exists()).toBe(shown)
  })

  it.each([
    [true, true],
    [false, false],
  ])('catalog with ship-to=%s -> ship-to block shown=%s', (offered, shown) => {
    const wrapper = mountEditor(false, false, false, false, offered)

    expect(wrapper.find('[data-test="ship-to-block"]').exists()).toBe(shown)
  })

  it('ship-to block toggle writes into the layout', async () => {
    const wrapper = mountEditor(false, false, false, false, true)

    await wrapper.find('[data-test="ship-to-block"] [data-test="block-enabled"]').trigger('click')

    expect(wrapper.props('modelValue').ship_to.enabled).toBe(true)
  })

  it('tax summary toggle writes into the layout', async () => {
    const wrapper = mountEditor(false, false, false, true)

    await wrapper.find('[data-test="items-tax-summary"]').trigger('click')

    expect(wrapper.props('modelValue').items.tax_summary).toBe(true)
  })

  it('logo top right toggle writes into the layout', async () => {
    const wrapper = mountEditor(false)
    const toggle = wrapper.find('[data-test="header-logo-top-right"]')

    await toggle.trigger('click')

    expect(wrapper.props('modelValue').header.logo_top_right).toBe(true)
  })

  it('logo left toggle is only shown with the logo toggle on and writes into the layout', async () => {
    const wrapper = mountEditor(false)
    expect(wrapper.find('[data-test="header-logo-left"]').exists()).toBe(false)

    await wrapper.find('[data-test="header-logo-top-right"]').trigger('click')
    await wrapper.setProps({ modelValue: wrapper.props('modelValue') })
    await wrapper.find('[data-test="header-logo-left"]').trigger('click')

    expect(wrapper.props('modelValue').header.logo_left).toBe(true)
  })

  it('title border toggle writes into the layout', async () => {
    const wrapper = mountEditor(false)

    await wrapper.find('[data-test="header-title-border"]').trigger('click')

    expect(wrapper.props('modelValue').header.title_border).toBe(true)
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

  it.each([
    [true, ['when-where', 'report', 'signature'], 1],
    [false, [], 2],
  ])('report document=%s shows the report blocks and parties=%i', (report, blocks, parties) => {
    const wrapper = mountEditor(false, report)

    for (const block of ['when-where', 'report', 'signature']) {
      expect(wrapper.find(`[data-test="${block}"]`).exists()).toBe(blocks.includes(block))
    }
    // a report prints the customer only, no supplier
    expect(wrapper.findAll('[data-test="party"]')).toHaveLength(parties)
  })

  it('declaration of conformity shows both text blocks, no report sections nor supplier', () => {
    const wrapper = mountEditor(false, false, true)

    expect(wrapper.findAll('[data-test="text-block"]')).toHaveLength(2)
    expect(wrapper.find('[data-test="when-where"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="signature"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="report"]').exists()).toBe(false)
    expect(wrapper.findAll('[data-test="party"]')).toHaveLength(1)
  })

  it('documents without text placeholders show no text blocks', () => {
    const wrapper = mountEditor(false, true)

    expect(wrapper.find('[data-test="text-block"]').exists()).toBe(false)
  })
})
