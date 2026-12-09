import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import WarehouseLocationSearchSelect from '../WarehouseLocationSearchSelect.vue'

const { getLocationsMock } = vi.hoisted(() => ({ getLocationsMock: vi.fn() }))

vi.mock('@/client', () => ({
  warehouseApiRoutesWarehouseGetWarehouseLocations: getLocationsMock,
}))

installQuasarPlugin()

const locations = [
  { code: 'A1-01', warehouse_name: 'Main' },
  { code: 'A1-010', warehouse_name: 'Main' },
  { code: 'B2-02', code_alias: 'M-B2-02 legacy-b2', warehouse_name: 'Main' },
]

const mountSelect = async (props: Record<string, unknown> = {}) => {
  getLocationsMock.mockResolvedValue({ data: { data: locations } })
  const wrapper = mount(WarehouseLocationSearchSelect, {
    props: { modelValue: null, ...props },
    attachTo: document.body,
  })
  await flushPromises()
  return wrapper
}

const scan = async (wrapper: Awaited<ReturnType<typeof mountSelect>>, text: string) => {
  const input = wrapper.find('input')
  await input.setValue(text)
  await flushPromises()
  await input.trigger('keyup', { key: 'Enter', keyCode: 13 })
  await flushPromises()
}

describe('WarehouseLocationSearchSelect', () => {
  beforeEach(() => vi.clearAllMocks())

  it.each([
    ['A1-01', 'A1-01'],
    ['a1-01', 'A1-01'],
    ['  b2-02 ', 'B2-02'],
  ])('Enter on exact code %j selects %s', async (typed, expected) => {
    const wrapper = await mountSelect()
    await scan(wrapper, typed)
    expect(wrapper.emitted('update:modelValue')?.at(-1)).toEqual([expected])
  })

  it.each([
    ['M-B2-02', 'B2-02'],
    ['m-b2-02', 'B2-02'],
    ['LEGACY-B2', 'B2-02'],
  ])('Enter on alias %j selects %s', async (typed, expected) => {
    const wrapper = await mountSelect()
    await scan(wrapper, typed)
    expect(wrapper.emitted('update:modelValue')?.at(-1)).toEqual([expected])
  })

  it.each([['A1'], ['nope'], ['M-B2'], ['']])('Enter on %j does not select', async (typed) => {
    const wrapper = await mountSelect()
    await scan(wrapper, typed)
    expect(wrapper.emitted('update:modelValue')).toBeUndefined()
  })

  it('does not crash when Enter is pressed before locations are loaded', async () => {
    getLocationsMock.mockReturnValue(new Promise(() => {}))
    const wrapper = mount(WarehouseLocationSearchSelect, {
      props: { modelValue: null },
      attachTo: document.body,
    })
    await scan(wrapper, 'A1-01')
    expect(wrapper.emitted('update:modelValue')).toBeUndefined()
  })

  it('focuses the input with the autofocus prop and via exposed focus()', async () => {
    const auto = await mountSelect({ autofocus: true })
    await flushPromises()
    expect(document.activeElement).toBe(auto.find('input').element)
    auto.unmount()

    const manual = await mountSelect()
    ;(manual.vm as unknown as { focus: () => void }).focus()
    await flushPromises()
    expect(document.activeElement).toBe(manual.find('input').element)
  })
})
