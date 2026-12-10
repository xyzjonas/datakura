import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import ProductImportResult from '../ProductImportResult.vue'

const mountResult = (result: object) =>
  mount(ProductImportResult, {
    props: { result: { created: 0, updated: 0, unchanged: 0, failed: 0, errors: [], ...result } },
    global: { stubs: { QMarkupTable: { template: '<table><slot /></table>' } } },
  })

describe('ProductImportResult', () => {
  it('shows the counters', () => {
    const wrapper = mountResult({ created: 3, updated: 2, unchanged: 1 })

    expect(wrapper.find('[data-test="created"]').text()).toBe('3')
    expect(wrapper.find('[data-test="updated"]').text()).toBe('2')
    expect(wrapper.find('[data-test="unchanged"]').text()).toBe('1')
    expect(wrapper.find('[data-test="error-row"]').exists()).toBe(false)
  })

  it('lists failed rows with their reasons', () => {
    const wrapper = mountResult({
      failed: 2,
      errors: [
        { row: 3, code: 'A', message: 'base_price: must not be negative' },
        { row: 7, code: '', message: 'code: is required' },
      ],
    })

    const rows = wrapper.findAll('[data-test="error-row"]')
    expect(rows).toHaveLength(2)
    expect(rows[0]!.text()).toContain('base_price: must not be negative')
    expect(rows[1]!.text()).toContain('7')
  })
})
