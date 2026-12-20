import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import type { ManufacturingOrderItemSchema } from '@/client'
import ManufacturingItemPriceDialog from '../ManufacturingItemPriceDialog.vue'
import ManufacturingItemPriceButton from '../ManufacturingItemPriceButton.vue'

installQuasarPlugin()

const makeItem = (added_price: number | null) =>
  ({
    id: 1,
    index: 0,
    issue_price: 100,
    added_price,
    in_product: { code: 'IN', name: 'Input', unit: 'kg' },
    out_product: { code: 'OUT', name: 'Output', unit: 'kg' },
  }) as unknown as ManufacturingOrderItemSchema

const mountDialog = (added_price: number | null) =>
  mount(ManufacturingItemPriceDialog, {
    props: { show: true, item: makeItem(added_price) },
    global: { stubs: { QDialog: { template: '<div><slot /></div>' } } },
  })

describe('ManufacturingItemPriceDialog', () => {
  it('shows the issue price and the live total', async () => {
    const w = mountDialog(null)
    expect(w.find('[data-test="issue-price"]').text()).toContain('100')
    await w.find('input').setValue('25')
    expect(w.find('[data-test="receipt-total"]').text().replace(/\s/g, '')).toContain('125')
  })

  it.each([
    ['0', 0],
    ['12.5', 12.5],
  ])('saves %s', async (typed, expected) => {
    const w = mountDialog(null)
    await w.find('input').setValue(typed)
    await w.find('form').trigger('submit')
    await flushPromises()
    expect(w.emitted('save')).toEqual([[expected]])
  })

  it.each(['', '-1'])('does not save %j', async (typed) => {
    const w = mountDialog(null)
    await w.find('input').setValue(typed)
    await w.find('form').trigger('submit')
    await flushPromises()
    expect(w.emitted('save')).toBeUndefined()
  })

  it('prefills the current price', () => {
    const w = mountDialog(7)
    expect((w.find('input').element as HTMLInputElement).value).toBe('7')
  })
})

describe('ManufacturingItemPriceButton', () => {
  it.each([
    [true, null, 'price-open', 'Zadat cenu'],
    [true, 5, 'price-open', 'Cena'],
    [false, 5, 'price-readonly', 'Cena'],
  ])('editable=%s price=%s', (editable, price, selector, text) => {
    const w = mount(ManufacturingItemPriceButton, { props: { item: makeItem(price), editable } })
    expect(w.find(`[data-test="${selector}"]`).text()).toContain(text)
  })

  it('renders nothing for internal / not priced rows', () => {
    const w = mount(ManufacturingItemPriceButton, { props: { item: makeItem(null) } })
    expect(w.find('[data-test]').exists()).toBe(false)
  })
})
