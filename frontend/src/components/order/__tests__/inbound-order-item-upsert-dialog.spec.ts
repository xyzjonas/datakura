import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import type { InboundOrderItemSchema } from '@/client'
import InboundOrderItemUpsertDialog from '../InboundOrderItemUpsertDialog.vue'

installQuasarPlugin()

const makeSource = (overrides: Partial<InboundOrderItemSchema> = {}) =>
  ({
    index: 2,
    amount: 4,
    unit_price: 5,
    total_price: 20,
    origin_country: 'DE',
    requires_certification: false,
    certification: null,
    product: { code: 'P1', name: 'Prod', unit: 'KS', purchase_price: 5, currency: 'CZK' },
    ...overrides,
  }) as unknown as InboundOrderItemSchema

const mountIt = (source?: InboundOrderItemSchema) =>
  mount(InboundOrderItemUpsertDialog, {
    props: { currency: 'CZK', show: true, source },
    global: {
      stubs: {
        QDialog: { template: '<div><slot /></div>' },
        QCard: { template: '<div><slot /></div>' },
        QForm: { template: '<form @submit.prevent="$emit(\'submit\')"><slot /></form>' },
        ProductSearchSelect: true,
        RouterLink: true,
        BatchBadge: true,
        InboundItemPricingPanel: true,
        ProductAvailability: true,
        CountrySelect: true,
      },
    },
  })

describe('InboundOrderItemUpsertDialog - certification', () => {
  it('hides the certificate input until the goods are flagged as certified', async () => {
    const wrapper = mountIt()
    expect(wrapper.find('[data-test="certification-fields"]').exists()).toBe(false)

    await wrapper.get('[data-test="requires-certification"]').trigger('click')

    expect(wrapper.find('[data-test="certification-fields"]').exists()).toBe(true)
  })

  it('emits the flag together with the (still empty) certificate draft', async () => {
    const wrapper = mountIt()
    await wrapper.get('[data-test="requires-certification"]').trigger('click')
    await wrapper.get('form').trigger('submit')

    const [item, keepOpen, draft] = wrapper.emitted('save')!.at(-1)!
    expect(item).toMatchObject({ requires_certification: true })
    expect(keepOpen).toBe(false)
    expect(draft).toMatchObject({ mode: 'new', code: '', file: null })
  })

  it('emits no draft for uncertified goods', async () => {
    const wrapper = mountIt()
    await wrapper.get('form').trigger('submit')

    const [item, , draft] = wrapper.emitted('save')!.at(-1)!
    expect(item).toMatchObject({ requires_certification: false })
    expect(draft).toBeNull()
  })
})

describe('InboundOrderItemUpsertDialog - edit mode', () => {
  it('is prefilled from the row and offers a single explicit save button', () => {
    const wrapper = mountIt(makeSource())
    expect(wrapper.text()).toContain('Upravit položku')
    expect(wrapper.find('[data-test="submit-and-new"]').exists()).toBe(false)
    expect(wrapper.get('[data-test="item-product"]').text()).toContain('P1')
  })

  it('emits nothing until saved, then the edited row with the derived unit price', async () => {
    const wrapper = mountIt(makeSource())
    expect(wrapper.emitted('save')).toBeUndefined()
    await wrapper.get('form').trigger('submit')

    const [item, keepOpen, draft] = wrapper.emitted('save')!.at(-1)!
    expect(item).toMatchObject({
      product_code: 'P1',
      amount: 4,
      total_price: 20,
      unit_price: 5,
      origin_country: 'DE',
      requires_certification: false,
    })
    expect(keepOpen).toBe(false)
    expect(draft).toBeNull()
  })

  it('keeps an attached certificate (no draft) until the user changes it', async () => {
    const wrapper = mountIt(
      makeSource({
        requires_certification: true,
        certification: { id: 1, code: 'C-1', description: '', attachment: null },
      } as Partial<InboundOrderItemSchema>),
    )
    expect(wrapper.get('[data-test="existing-certification"]').text()).toContain('C-1')
    await wrapper.get('form').trigger('submit')
    expect(wrapper.emitted('save')!.at(-1)![2]).toBeNull()

    await wrapper.get('[data-test="change-certification"]').trigger('click')
    expect(wrapper.find('[data-test="existing-certification"]').exists()).toBe(false)
    await wrapper.get('form').trigger('submit')
    expect(wrapper.emitted('save')!.at(-1)![2]).toMatchObject({ mode: 'new' })
  })
})
