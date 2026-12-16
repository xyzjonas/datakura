import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import ProductSpreadsheetMenu from '../ProductSpreadsheetMenu.vue'

const passthrough = (tag: string) => ({ template: `<${tag}><slot /></${tag}>` })

const mountMenu = (props: { total?: number }) =>
  mount(ProductSpreadsheetMenu, {
    props: { filters: {}, ...props },
    global: {
      stubs: {
        QBtn: passthrough('div'),
        QMenu: passthrough('div'),
        QList: passthrough('div'),
        QItem: passthrough('div'),
        QItemSection: passthrough('div'),
        QIcon: true,
        ProductImportDialog: true,
        ProductBasePriceRecalculationDialog: true,
      },
      directives: { closePopup: {} },
    },
  })

describe('ProductSpreadsheetMenu', () => {
  it.each([0, 1, 1234])('shows the exported total (%i) in parentheses', (total) => {
    const wrapper = mountMenu({ total })

    expect(wrapper.find('[data-test="export-total"]').text()).toBe(`(${total})`)
  })

  it('hides the total when unknown', () => {
    const wrapper = mountMenu({})

    expect(wrapper.find('[data-test="export-total"]').exists()).toBe(false)
  })

  it.each([0, 1, 1234])('shows the base price recalculation total (%i)', (total) => {
    const wrapper = mountMenu({ total })

    expect(wrapper.find('[data-test="base-price-total"]').text()).toBe(`(${total})`)
  })

  it('hides the base price recalculation total when unknown', () => {
    const wrapper = mountMenu({})

    expect(wrapper.find('[data-test="base-price-total"]').exists()).toBe(false)
  })

  it('offers the base price recalculation', () => {
    const wrapper = mountMenu({})

    expect(wrapper.find('[data-test="base-price"]').text()).toContain('základní prodejní ceny')
  })

  it('offers the catalog backup', () => {
    const wrapper = mountMenu({})

    expect(wrapper.find('[data-test="backup"]').text()).toContain('Zálohovat katalog')
  })
})
