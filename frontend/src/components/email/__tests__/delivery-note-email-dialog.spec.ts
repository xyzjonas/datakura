import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import DeliveryNoteEmailDialog from '@/components/email/DeliveryNoteEmailDialog.vue'

const mocks = vi.hoisted(() => ({ draft: vi.fn() }))

vi.mock('@/client', () => ({ warehouseApiRoutesGateEmailsGetEmailDraft: mocks.draft }))
vi.mock('@/composables/use-api', () => ({
  useApi: () => ({ onResponse: (response: { data?: unknown }) => response.data }),
}))

const EmailGateDialog = {
  props: ['show'],
  template: '<div data-test="dialog" :data-open="show" />',
}

// v-model:available / v-model:open are wired back like a parent would do it
const mountButton = (completed: boolean, quick = false) => {
  const wrapper = mount(DeliveryNoteEmailDialog, {
    props: {
      orderCode: 'OP1',
      completed,
      quick,
      available: false,
      open: false,
      'onUpdate:available': (value: boolean) => wrapper.setProps({ available: value }),
      'onUpdate:open': (value: boolean) => wrapper.setProps({ open: value }),
    },
    global: { stubs: { EmailGateDialog } },
  })
  return wrapper
}

const draft = (applies: boolean, smtp = true, automatic = true) => ({
  data: { data: { applies, smtp_configured: smtp, automatic } },
})

describe('DeliveryNoteEmailDialog', () => {
  beforeEach(() => mocks.draft.mockReset())

  it('offers the entry point (without a popup) for an already completed pickup', async () => {
    mocks.draft.mockResolvedValue(draft(true))
    const wrapper = mountButton(true)
    await flushPromises()

    expect(wrapper.props('available')).toBe(true)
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

  it('offers the entry point but does not pop up for a non-pickup', async () => {
    mocks.draft.mockResolvedValue(draft(true, true, false))
    const wrapper = mountButton(false)

    await wrapper.setProps({ completed: true })
    await flushPromises()

    expect(wrapper.props('available')).toBe(true)
    expect(wrapper.find('[data-test="dialog"]').attributes('data-open')).toBe('false')
  })

  it('does not pop up for a quick sell, the entry point stays', async () => {
    mocks.draft.mockResolvedValue(draft(true))
    const wrapper = mountButton(false, true)

    await wrapper.setProps({ completed: true })
    await flushPromises()

    expect(wrapper.props('available')).toBe(true)
    expect(wrapper.find('[data-test="dialog"]').attributes('data-open')).toBe('false')
  })

  it.each([
    ['not applicable', draft(false)],
    ['no SMTP server', draft(true, false)],
    ['failed request', { data: undefined }],
  ])('stays hidden: %s', async (_name, response) => {
    mocks.draft.mockResolvedValue(response)
    const wrapper = mountButton(true)
    await flushPromises()
    await wrapper.setProps({ completed: false })
    await wrapper.setProps({ completed: true })
    await flushPromises()

    expect(wrapper.props('available')).toBe(false)
    expect(wrapper.find('[data-test="dialog"]').attributes('data-open')).toBe('false')
  })
})
