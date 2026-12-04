import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import LocationSelectionDialog from '../LocationSelectionDialog.vue'

const { getLocationsMock } = vi.hoisted(() => ({ getLocationsMock: vi.fn() }))

vi.mock('@/client', () => ({
  warehouseApiRoutesWarehouseGetWarehouseLocations: getLocationsMock,
}))

vi.mock('@/composables/use-api', () => ({
  useApi: () => ({
    onResponse: (r: { data?: unknown }) => r.data,
  }),
}))

installQuasarPlugin()

const locations = [
  { code: 'A1-01', warehouse_name: 'Main', is_putaway: false },
  { code: 'A1-010', warehouse_name: 'Main', is_putaway: false },
]

const item = { product: { code: 'P1', name: 'Product' } } as never

const open = async () => {
  getLocationsMock.mockResolvedValue({ data: { data: locations } })
  const wrapper = mount(LocationSelectionDialog, {
    props: { item, show: true },
    attachTo: document.body,
    global: { stubs: { QDialog: { template: '<div><slot /></div>' } } },
  })
  await flushPromises()
  return wrapper
}

describe('LocationSelectionDialog scanner flow', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('renders the code input with autofocus on open', async () => {
    const wrapper = await open()
    expect(document.activeElement).toBe(wrapper.find('input').element)
  })

  it.each([['A1-01'], ['a1-01'], [' A1-01 ']])(
    'Enter on exact code %j confirms it',
    async (typed) => {
      const wrapper = await open()
      const input = wrapper.find('input')
      await input.setValue(typed)
      await input.trigger('keydown', { key: 'Enter', keyCode: 13 })
      await flushPromises()
      expect(wrapper.emitted('confirm')?.[0]?.[0]).toMatchObject({ code: 'A1-01' })
    },
  )

  it.each([['A1'], ['unknown'], ['']])('Enter on %j does not confirm', async (typed) => {
    const wrapper = await open()
    const input = wrapper.find('input')
    await input.setValue(typed)
    await input.trigger('keydown', { key: 'Enter', keyCode: 13 })
    await flushPromises()
    expect(wrapper.emitted('confirm')).toBeUndefined()
  })
})
