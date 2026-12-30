import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import MobileHome from '../MobileHome.vue'

installQuasarPlugin()

describe('MobileHome', () => {
  it.each(['Nabídky', 'Faktury', 'Dobropisy'])('has no entry point to admin-only %s', (label) => {
    const wrapper = mount(MobileHome, {
      global: { stubs: { CodeSearch: true, RouterLink: true, 'router-link': true } },
    })
    expect(wrapper.text()).not.toContain(label)
  })
})
