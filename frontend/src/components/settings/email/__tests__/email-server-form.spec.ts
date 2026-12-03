import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { Notify } from 'quasar'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import EmailServerForm from '../EmailServerForm.vue'

installQuasarPlugin({ plugins: { Notify } })

const { update } = vi.hoisted(() => ({ update: vi.fn() }))

vi.mock('@/client', () => ({ warehouseApiRoutesEmailUpdateEmailSettings: update }))
vi.mock('@/composables/use-api', () => ({
  useApi: () => ({ onResponse: (res: { data?: unknown }) => res }),
}))

const settings = {
  host: 'smtp.example.com',
  port: 587,
  username: '',
  has_password: false,
  security: 'starttls',
  timeout: 30,
  from_email: 'sklad@example.com',
  from_name: '',
  reply_to: '',
  is_configured: true,
}

const mountForm = (overrides: Record<string, unknown>) =>
  mount(EmailServerForm, {
    props: { modelValue: { ...settings, ...overrides } as never },
    attachTo: document.body,
  })

describe('EmailServerForm validation', () => {
  beforeEach(() => update.mockReset().mockResolvedValue({ data: { data: settings } }))

  it.each([
    ['host', { host: '' }, 'email-host'],
    ['sender', { from_email: '' }, 'email-from-email'],
    ['port', { port: null }, 'email-port'],
  ])('blocks submit and flags an empty %s', async (_name, overrides, testId) => {
    const wrapper = mountForm(overrides)
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(update).not.toHaveBeenCalled()
    const field = wrapper.find(`[data-test="${testId}"]`).element.closest('.q-field')
    expect(field?.classList.contains('q-field--error')).toBe(true)
    wrapper.unmount()
  })

  it('submits a valid form', async () => {
    const wrapper = mountForm({})
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(update).toHaveBeenCalledOnce()
    wrapper.unmount()
  })
})
