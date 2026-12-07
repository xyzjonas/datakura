import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import BankAccountSelect from '../BankAccountSelect.vue'

installQuasarPlugin()

const { getAccounts } = vi.hoisted(() => ({ getAccounts: vi.fn() }))

vi.mock('@/client', () => ({
  warehouseApiRoutesBankAccountsGetBankAccounts: getAccounts,
}))

const QSelectStub = {
  props: ['modelValue', 'options'],
  emits: ['update:modelValue'],
  template: `<div>
    <span v-for="opt in options" :key="opt.value" data-testid="opt">{{ opt.label }}|{{ opt.value }}</span>
  </div>`,
}

const mountSelect = (modelValue: number | null = null) =>
  mount(BankAccountSelect, {
    props: { modelValue },
    global: { stubs: { QSelect: QSelectStub } },
  })

describe('BankAccountSelect', () => {
  beforeEach(() => getAccounts.mockReset())

  it('offers the accounts with their currency, valued by id', async () => {
    getAccounts.mockResolvedValue({
      data: { data: [{ id: 7, name: 'Fio', currency: 'CZK' }] },
    })

    const wrapper = mountSelect()
    await flushPromises()

    expect(wrapper.findAll('[data-testid="opt"]').map((o) => o.text())).toEqual(['Fio (CZK)|7'])
  })

  it.each([
    ['an error', { error: { detail: 'boom' } }],
    ['no data', {}],
  ])('has no options on %s', async (_name, response) => {
    getAccounts.mockResolvedValue(response)

    const wrapper = mountSelect()
    await flushPromises()

    expect(wrapper.findAll('[data-testid="opt"]')).toHaveLength(0)
  })

  it('emits the selected id and null when cleared', async () => {
    getAccounts.mockResolvedValue({ data: { data: [] } })
    const wrapper = mountSelect(7)
    await flushPromises()

    const select = wrapper.getComponent(QSelectStub)
    select.vm.$emit('update:modelValue', null)

    expect(wrapper.emitted('update:modelValue')?.[0]).toEqual([null])
  })
})
