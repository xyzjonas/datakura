import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import DeliveryNoteEmailButton from '@/components/email/DeliveryNoteEmailButton.vue'

const mocks = vi.hoisted(() => ({ draft: vi.fn() }))

vi.mock('@/client', () => ({ warehouseApiRoutesGateEmailsGetEmailDraft: mocks.draft }))
vi.mock('@/composables/use-api', () => ({
  useApi: () => ({ onResponse: (response: { data?: unknown }) => response.data }),
}))

const EmailGateDialog = {
  props: ['show'],
  template: '<div data-test="dialog" :data-open="show" />',
}

const mountButton = (completed: boolean) =>
  mount(DeliveryNoteEmailButton, {
    props: { orderCode: 'OP1', completed },
    global: {
      stubs: {
        EmailGateDialog,
        'q-btn': { template: '<button><slot /></button>' },
        'q-tooltip': true,
      },
    },
  })

const draft = (applies: boolean, smtp = true) => ({
  data: { data: { applies, smtp_configured: smtp } },
})

describe('DeliveryNoteEmailButton', () => {
  beforeEach(() => mocks.draft.mockReset())

  it('offers the button (without a popup) for an already completed pickup', async () => {
    mocks.draft.mockResolvedValue(draft(true))
    const wrapper = mountButton(true)
    await flushPromises()

    expect(wrapper.find('[data-test="delivery-note-send-email"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="dialog"]').attributes('data-open')).toBe('false')
  })

  it('opens the dialog right when the výdejka completes during the visit', async () => {
    mocks.draft.mockResolvedValue(draft(true))
    const wrapper = mountButton(false)
    expect(mocks.draft).not.toHaveBeenCalled()

    await wrapper.setProps({ completed: true })
    await flushPromises()

    expect(wrapper.find('[data-test="dialog"]').attributes('data-open')).toBe('true')
  })

  it.each([
    ['not a personal pickup', draft(false)],
    ['no SMTP server', draft(true, false)],
    ['failed request', { data: undefined }],
  ])('stays hidden: %s', async (_name, response) => {
    mocks.draft.mockResolvedValue(response)
    const wrapper = mountButton(true)
    await flushPromises()
    await wrapper.setProps({ completed: false })
    await wrapper.setProps({ completed: true })
    await flushPromises()

    expect(wrapper.find('[data-test="delivery-note-send-email"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="dialog"]').attributes('data-open')).toBe('false')
  })
})
