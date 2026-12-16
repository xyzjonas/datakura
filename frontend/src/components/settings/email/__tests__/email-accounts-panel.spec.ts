import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import EmailAccountsPanel from '../EmailAccountsPanel.vue'

installQuasarPlugin()

const mocks = vi.hoisted(() => ({ list: vi.fn() }))

vi.mock('@/client', () => ({ warehouseApiRoutesEmailGetEmailAccounts: mocks.list }))
vi.mock('@/composables/use-email-accounts', () => ({ loadEmailAccounts: vi.fn() }))
vi.mock('@/composables/use-api', () => ({
  useApi: () => ({ onResponse: (res: { data?: unknown }) => res }),
}))

const account = (id: number, name: string) => ({ id, name, is_configured: true })

const stubs = {
  EmailAccountForm: {
    props: ['modelValue'],
    template: '<div data-test="form">{{ modelValue ? modelValue.name : "NEW" }}</div>',
  },
  EmailTestPanel: {
    props: ['account'],
    template: '<div data-test="test-panel">{{ account.name }}</div>',
  },
}

const mountPanel = async () => {
  const wrapper = mount(EmailAccountsPanel, { global: { stubs }, attachTo: document.body })
  await flushPromises()
  return wrapper
}

describe('EmailAccountsPanel', () => {
  beforeEach(() => {
    mocks.list.mockReset()
    mocks.list.mockResolvedValue({ data: [account(1, 'Main'), account(2, 'Other')] })
  })

  it('shows only the first account and its test panel, one tab per account', async () => {
    const wrapper = await mountPanel()

    expect(wrapper.findAll('[data-test="form"]')).toHaveLength(1)
    expect(wrapper.find('[data-test="form"]').text()).toBe('Main')
    expect(wrapper.find('[data-test="test-panel"]').text()).toBe('Main')
    expect(wrapper.find('[data-test="email-tab-1"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="email-tab-2"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('switches the account (and its test) via the tabs', async () => {
    const wrapper = await mountPanel()
    await wrapper.find('[data-test="email-tab-2"]').trigger('click')

    expect(wrapper.find('[data-test="form"]').text()).toBe('Other')
    expect(wrapper.find('[data-test="test-panel"]').text()).toBe('Other')
    wrapper.unmount()
  })

  it('plus opens a new-account tab without a test panel', async () => {
    const wrapper = await mountPanel()
    await wrapper.find('[data-test="email-add-account"]').trigger('click')

    expect(wrapper.find('[data-test="email-tab-new"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="form"]').text()).toBe('NEW')
    expect(wrapper.find('[data-test="test-panel"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('invites to add the first account when there is none', async () => {
    mocks.list.mockResolvedValue({ data: [] })
    const wrapper = await mountPanel()

    expect(wrapper.find('[data-test="email-account-card"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('přidejte první')
    wrapper.unmount()
  })
})
