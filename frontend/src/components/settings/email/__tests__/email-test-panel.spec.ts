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

vi.mock('@/composables/use-email-accounts', async () => {
  const { ref } = await import('vue')
  return {
    useEmailAccounts: () => ({
      accounts: ref([
        { id: 1, name: 'Main', from_email: 'a@x.cz', is_default: true, is_configured: true },
        { id: 2, name: 'Other', from_email: 'b@x.cz', is_default: false, is_configured: true },
        { id: 3, name: 'Empty', from_email: '', is_default: false, is_configured: false },
      ]),
      loading: ref(false),
      reload: () => {},
    }),
  }
})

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
  EmailAccountSelect: {
    props: ['modelValue'],
    emits: ['update:modelValue'],
    template:
      '<select data-test="account" :value="modelValue" @change="$emit(\'update:modelValue\', Number($event.target.value))"><option :value="1">1</option><option :value="2">2</option><option :value="3">3</option></select>',
  },
}

const mountPanel = () => mount(EmailTestPanel, { global: { stubs } })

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

  it('tests the default account first and the picked one afterwards', async () => {
    mocks.testConnection.mockResolvedValue({ data: { success: true } })
    const wrapper = mountPanel()

    await wrapper.find('[data-test="email-test-connection"]').trigger('click')
    await wrapper.find('select').setValue(2)
    await wrapper.find('[data-test="email-test-connection"]').trigger('click')
    await flushPromises()

    const used = mocks.testConnection.mock.calls.map(([arg]) => arg.path.account_id)
    expect(used[0]).toBe(1)
    expect(used.at(-1)).toBe(2)
  })

  it('sends with the picked account', async () => {
    mocks.send.mockResolvedValue({ data: { data: { execution: 'in_process', job_id: null } } })
    const wrapper = mountPanel()

    await wrapper.find('select').setValue(2)
    await wrapper.findAll('input')[0]!.setValue('a@example.com')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(mocks.send.mock.calls[0]![0].body.account_id).toBe(2)
  })

  it('disables testing until the account is configured', async () => {
    const wrapper = mountPanel()
    await wrapper.find('select').setValue(3)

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
