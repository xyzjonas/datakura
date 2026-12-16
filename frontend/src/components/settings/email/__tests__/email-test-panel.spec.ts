import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import EmailTestPanel from '@/components/settings/email/EmailTestPanel.vue'

const mocks = vi.hoisted(() => ({
  testConnection: vi.fn(),
  send: vi.fn(),
  getJob: vi.fn(),
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesEmailTestEmailConnection: mocks.testConnection,
  warehouseApiRoutesEmailTestEmailSend: mocks.send,
  warehouseApiRoutesEmailGetEmailJob: mocks.getJob,
}))

vi.mock('@/composables/use-api', () => ({
  useApi: () => ({
    onResponse: (response: { data?: unknown }) => response.data,
  }),
}))

const stubs = {
  'q-card': { template: '<div><slot /></div>' },
  'q-banner': { template: '<div><slot /></div>' },
  'q-separator': true,
  'q-icon': true,
  'q-form': { template: '<form @submit.prevent="$emit(\'submit\')"><slot /></form>' },
  'q-btn': {
    props: ['label', 'disable'],
    template: '<button :disabled="disable" @click="$emit(\'click\')">{{ label }}</button>',
  },
  'q-btn-toggle': {
    props: ['modelValue', 'options'],
    emits: ['update:modelValue'],
    template:
      '<div><button v-for="o in options" :key="o.value" :data-value="o.value" @click="$emit(\'update:modelValue\', o.value)">{{ o.label }}</button></div>',
  },
  'q-input': {
    props: ['modelValue'],
    emits: ['update:modelValue'],
    template:
      '<input :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
  },
  'q-file': { template: '<div />' },
}

const accounts = {
  main: { id: 1, is_configured: true },
  empty: { id: 3, is_configured: false },
}

const mountPanel = (account: Record<string, unknown> = accounts.main, dirty = false) =>
  mount(EmailTestPanel, { props: { account: account as never, dirty }, global: { stubs } })

describe('EmailTestPanel', () => {
  beforeEach(() => {
    Object.values(mocks).forEach((mock) => mock.mockReset())
  })

  it('reports a working connection', async () => {
    mocks.testConnection.mockResolvedValue({ data: { success: true } })
    const wrapper = mountPanel()

    await wrapper.find('[data-test="email-test-connection"]').trigger('click')
    await flushPromises()

    expect(wrapper.find('[data-test="email-test-result"]').text()).toContain('v pořádku')
  })

  it('reports a failing connection', async () => {
    mocks.testConnection.mockResolvedValue({ data: undefined })
    const wrapper = mountPanel()

    await wrapper.find('[data-test="email-test-connection"]').trigger('click')
    await flushPromises()

    expect(wrapper.find('[data-test="email-test-result"]').text()).toContain('nezdařilo')
  })

  it('tests the connection of its own account', async () => {
    mocks.testConnection.mockResolvedValue({ data: { success: true } })
    const wrapper = mountPanel()

    await wrapper.find('[data-test="email-test-connection"]').trigger('click')
    await flushPromises()

    expect(mocks.testConnection).toHaveBeenCalledWith({ path: { account_id: 1 } })
  })

  it('sends with its own account', async () => {
    mocks.send.mockResolvedValue({ data: { data: { execution: 'in_process', job_id: null } } })
    const wrapper = mountPanel()

    await wrapper.findAll('input')[0]!.setValue('a@example.com')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(mocks.send.mock.calls[0]![0].body.account_id).toBe(1)
  })

  it.each([
    ['not configured', accounts.empty, false],
    ['edited but not saved', accounts.main, true],
  ])('disables testing while the account is %s', (_name, account, dirty) => {
    const wrapper = mountPanel(account, dirty)

    expect(wrapper.find('[data-test="email-test-connection"]').attributes('disabled')).toBeDefined()
    expect(wrapper.find('[data-test="email-test-send"]').attributes('disabled')).toBeDefined()
  })

  it('sends in-process without polling any job', async () => {
    mocks.send.mockResolvedValue({ data: { data: { execution: 'in_process', job_id: null } } })
    const wrapper = mountPanel()

    await wrapper.find('[data-value="in_process"]').trigger('click')
    const inputs = wrapper.findAll('input')
    await inputs[0]!.setValue('a@example.com, b@example.com ,')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    const { body } = mocks.send.mock.calls[0]![0]
    expect(body.to).toEqual(['a@example.com', 'b@example.com'])
    expect(body.execution).toBe('in_process')
    expect(mocks.getJob).not.toHaveBeenCalled()
    expect(wrapper.find('[data-test="email-test-result"]').text()).toContain('přímo')
  })

  it('follows a queued job to its failure', async () => {
    mocks.send.mockResolvedValue({ data: { data: { execution: 'queue', job_id: 'job-1' } } })
    mocks.getJob.mockResolvedValue({
      data: { data: { job_id: 'job-1', state: 'failed', error: 'SMTPAuthenticationError' } },
    })
    const wrapper = mountPanel()

    await wrapper.findAll('input')[0]!.setValue('a@example.com')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(mocks.send.mock.calls[0]![0].body.execution).toBe('queue')
    expect(mocks.getJob).toHaveBeenCalledWith({ path: { job_id: 'job-1' } })
    expect(wrapper.find('[data-test="email-test-result"]').text()).toContain(
      'SMTPAuthenticationError',
    )
  })
})
