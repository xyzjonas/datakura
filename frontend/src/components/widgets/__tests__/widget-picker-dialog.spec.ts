import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import { DASHBOARD_WIDGETS } from '../dashboard-widgets'
import WidgetPickerDialog from '../WidgetPickerDialog.vue'

installQuasarPlugin()

const mountDialog = (placed: string[]) =>
  mount(WidgetPickerDialog, {
    props: { modelValue: true, placed },
    global: {
      stubs: {
        QDialog: { template: '<div><slot /></div>' },
        WidgetPreview: true,
      },
    },
  })

describe('WidgetPickerDialog', () => {
  it('lists every widget of the catalogue', () => {
    const wrapper = mountDialog([])

    expect(wrapper.findAll('button[data-testid^="pick-"]')).toHaveLength(DASHBOARD_WIDGETS.length)
  })

  it('emits the picked key and closes', async () => {
    const wrapper = mountDialog([])
    const key = DASHBOARD_WIDGETS[0]!.key

    await wrapper.find(`[data-testid="pick-${key}"]`).trigger('click')

    expect(wrapper.emitted('select')).toEqual([[key]])
    expect(wrapper.emitted('update:modelValue')).toEqual([[false]])
  })

  it('disables unique widgets that are already placed', async () => {
    const placed = DASHBOARD_WIDGETS[0]!.key
    const wrapper = mountDialog([placed])

    const placedButton = wrapper.find(`[data-testid="pick-${placed}"]`)
    const freeButton = wrapper.find(`[data-testid="pick-${DASHBOARD_WIDGETS[1]!.key}"]`)

    expect(placedButton.attributes('disabled')).toBeDefined()
    expect(freeButton.attributes('disabled')).toBeUndefined()
    await placedButton.trigger('click')
    expect(wrapper.emitted('select')).toBeUndefined()
  })
})
