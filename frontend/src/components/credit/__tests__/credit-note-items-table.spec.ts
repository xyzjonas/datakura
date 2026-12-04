import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import CreditNoteItemsTable from '../CreditNoteItemsTable.vue'

installQuasarPlugin()

const item = (id: number, overrides: Record<string, unknown> = {}) => ({
  created: '2026-04-01T10:00:00Z',
  changed: '2026-04-01T10:00:00Z',
  id,
  product: { code: `SKU-${id}`, name: `Product ${id}`, unit: 'ks' },
  amount: 3,
  unit_price: 10,
  tax_rate: 21,
  total_price: 30,
  ...overrides,
})

const mountTable = (items: ReturnType<typeof item>[] = [item(1), item(2, { tax_rate: 12 })]) =>
  mount(CreditNoteItemsTable, { props: { items: items as never, currency: 'CZK' } })

type Wrapper = ReturnType<typeof mountTable>

const edit = async (wrapper: Wrapper) => wrapper.get('[data-test="edit-items"]').trigger('click')
const input = (wrapper: Wrapper, test: string) => wrapper.get(`[data-test="${test}"]`)
const text = (wrapper: Wrapper, test: string) => wrapper.get(`[data-test="${test}"]`).text()

describe('CreditNoteItemsTable', () => {
  it('shows the net total and the total with VAT taxed per rate', () => {
    const wrapper = mountTable()

    expect(text(wrapper, 'total-net')).toContain('60.00 CZK')
    // 30 @ 21 % = 36.30, 30 @ 12 % = 33.60
    expect(text(wrapper, 'total-gross')).toContain('69.90 CZK')
  })

  it('shows an empty note as zero', () => {
    const wrapper = mountTable([])

    expect(text(wrapper, 'total-net')).toContain('0.00 CZK')
    expect(text(wrapper, 'total-gross')).toContain('0.00 CZK')
  })

  it('previews edits, keeps untouched totals and emits only the changed rows', async () => {
    const wrapper = mountTable()
    await edit(wrapper)

    await input(wrapper, 'amount-2').setValue('2')
    await input(wrapper, 'unit-price-2').setValue('0.335')
    await input(wrapper, 'tax-rate-2').setValue('0')

    // 2 x 0.34 (the price is rounded to cents first)
    expect(text(wrapper, 'total-2')).toContain('0.68')
    expect(text(wrapper, 'total-1')).toContain('30.00')
    expect(text(wrapper, 'total-net')).toContain('30.68 CZK')
    // 30 @ 21 % + 0.68 @ 0 %
    expect(text(wrapper, 'total-gross')).toContain('36.98 CZK')

    await wrapper.get('[data-test="save-items"]').trigger('click')
    expect(wrapper.emitted('save')).toEqual([
      [[{ id: 2, amount: 2, unit_price: 0.335, tax_rate: 0 }]],
    ])
  })

  it('cannot save before something changed', async () => {
    const wrapper = mountTable()
    await edit(wrapper)

    expect(wrapper.get('[data-test="save-items"]').attributes('disabled')).toBeDefined()
  })

  it.each([
    ['amount-1', '0'],
    ['amount-1', '-1'],
    ['unit-price-1', '-0.01'],
    ['tax-rate-1', '-1'],
    ['tax-rate-1', '100.5'],
  ])('refuses to save %s = %s', async (field, value) => {
    const wrapper = mountTable()
    await edit(wrapper)

    await input(wrapper, field).setValue(value)

    expect(wrapper.get('[data-test="save-items"]').attributes('disabled')).toBeDefined()
  })

  it('accepts the VAT bounds 0 and 100', async () => {
    const wrapper = mountTable()
    await edit(wrapper)

    await input(wrapper, 'tax-rate-1').setValue('100')

    expect(wrapper.get('[data-test="save-items"]').attributes('disabled')).toBeUndefined()
  })

  it('drops the draft on cancel', async () => {
    const wrapper = mountTable()
    await edit(wrapper)
    await input(wrapper, 'amount-1').setValue('9')

    await wrapper
      .findAll('button')
      .find((b) => b.text().includes('Zrušit'))!
      .trigger('click')

    expect(wrapper.emitted('update:editing')?.at(-1)).toEqual([false])
    expect(text(wrapper, 'total-net')).toContain('60.00 CZK')
  })
})
