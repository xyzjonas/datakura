import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import LinkedEntitiesCard from '../LinkedEntitiesCard.vue'

const isAdmin = ref(true)
vi.mock('@/composables/use-auth', () => ({ useAuth: () => ({ isAdmin }) }))

installQuasarPlugin()

describe('LinkedEntitiesCard', () => {
  it.each([
    [true, true],
    [false, false],
  ])('invoice + credit note sections (admin=%s -> visible=%s)', (admin, visible) => {
    isAdmin.value = admin
    const wrapper = mount(LinkedEntitiesCard, {
      props: { showInvoice: true, showCreditNote: true, creditNotes: [] },
      global: { stubs: { RouterLink: true, 'router-link': true } },
    })
    expect(wrapper.text().includes('Žádný Dobropis')).toBe(visible)
  })
})
