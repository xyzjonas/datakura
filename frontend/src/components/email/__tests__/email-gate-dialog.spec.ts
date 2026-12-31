import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import EmailGateDialog from '@/components/email/EmailGateDialog.vue'

const mocks = vi.hoisted(() => ({
  draft: vi.fn(),
  send: vi.fn(),
  startPdf: vi.fn(),
  getPdf: vi.fn(),
  notify: vi.fn(),
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesGateEmailsGetEmailDraft: mocks.draft,
  warehouseApiRoutesGateEmailsSendGateEmail: mocks.send,
  warehouseApiRoutesPdfJobsStartPdfJob: mocks.startPdf,
  warehouseApiRoutesPdfJobsGetPdfJob: mocks.getPdf,
}))

vi.mock('@/composables/use-api', () => ({
  useApi: () => ({ onResponse: (response: { data?: unknown }) => response.data }),
}))

vi.mock('quasar', async (importOriginal) => ({
  ...(await importOriginal<typeof import('quasar')>()),
  useQuasar: () => ({ notify: mocks.notify }),
}))

const stubs = {
  'q-editor': {
    props: ['modelValue'],
    emits: ['update:modelValue'],
    template:
      '<textarea :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
  },
  'q-dialog': {
    emits: ['before-show'],
    mounted() {
      ;(this as unknown as { $emit: (e: string) => void }).$emit('before-show')
    },
    template: '<div><slot /></div>',
  },
  'q-card': { template: '<div><slot /></div>' },
  'q-card-section': { template: '<div><slot /></div>' },
  'q-card-actions': { template: '<div><slot /></div>' },
  'q-banner': { template: '<div><slot /><slot name="action" /></div>' },
  'q-spinner': true,
  'q-icon': true,
  'q-tooltip': true,
  'router-link': { template: '<a><slot /></a>' },
  'q-form': {
    emits: ['submit'],
    template: '<form @submit.prevent="$emit(\'submit\')"><slot /></form>',
  },
  'q-checkbox': {
    props: ['modelValue'],
    emits: ['update:modelValue'],
    template:
      '<input type="checkbox" :checked="modelValue" @change="$emit(\'update:modelValue\', $event.target.checked)" />',
  },
  'q-btn': {
    props: ['label', 'type'],
    template: '<button :type="type || \'button\'" @click="$emit(\'click\')">{{ label }}</button>',
  },
  EmailAccountSelect: {
    props: ['modelValue'],
    emits: ['update:modelValue'],
    template:
      '<select data-test="email-gate-account" :value="modelValue" @change="$emit(\'update:modelValue\', Number($event.target.value))"><option :value="4">4</option><option :value="9">9</option></select>',
  },
  'q-input': {
    props: ['modelValue'],
    emits: ['update:modelValue'],
    template:
      '<input :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
  },
}

const directives = { 'close-popup': {} }

const draft = (overrides: Record<string, unknown> = {}) => ({
  data: {
    data: {
      gate: 'outbound_order',
      record_code: 'OP1',
      label: 'Potvrzení objednávky (OP)',
      applies: true,
      reason: null,
      confirms: true,
      smtp_configured: true,
      to: ['buyer@example.com'],
      subject: 'Potvrzení objednávky OP1',
      body: 'Dobrý den',
      account_id: 4,
      attachment: { filename: 'OP1.pdf', label: 'Potvrzení (OP1.pdf)' },
      ...overrides,
    },
  },
})

const mountDialog = async (gate = 'outbound_order') => {
  const wrapper = mount(EmailGateDialog, {
    props: { show: true, gate: gate as never, recordCode: 'OP1' },
    slots: { default: '<span data-test="explanation">What happens</span>' },
    global: { stubs, directives },
  })
  await flushPromises()
  return wrapper
}

describe('EmailGateDialog', () => {
  beforeEach(() => {
    Object.values(mocks).forEach((mock) => mock.mockReset())
  })

  it('prefills the form from the draft and explains the action', async () => {
    mocks.draft.mockResolvedValue(draft())
    const wrapper = await mountDialog()

    expect(mocks.draft).toHaveBeenCalledWith({
      path: { gate: 'outbound_order', record_code: 'OP1' },
    })
    expect((wrapper.find('[data-test="email-gate-to"]').element as HTMLInputElement).value).toBe(
      'buyer@example.com',
    )
    expect(wrapper.find('[data-test="explanation"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="email-gate-attachment"]').text()).toContain('OP1.pdf')
    // points to where the behaviour is configured
    expect(wrapper.find('[data-test="email-gate-hint"]').text()).toContain('e-mailových šablon')
  })

  it('sends the edited e-mail', async () => {
    mocks.draft.mockResolvedValue(draft())
    mocks.send.mockResolvedValue({
      data: { data: { confirmed: true, email: { execution: 'queue', job_id: 'j' } } },
    })
    const wrapper = await mountDialog()

    const inputs = wrapper.findAll('input')
    const to = wrapper.find('[data-test="email-gate-to"]')
    await to.setValue('a@example.com, b@example.com')
    expect(inputs.length).toBeGreaterThan(0)
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(mocks.send).toHaveBeenCalledWith({
      path: { gate: 'outbound_order', record_code: 'OP1' },
      body: expect.objectContaining({
        send_email: true,
        to: ['a@example.com', 'b@example.com'],
        subject: 'Potvrzení objednávky OP1',
        body: 'Dobrý den',
        body_is_html: true,
        account_id: 4,
      }),
    })
    expect(wrapper.emitted('done')).toHaveLength(1)
    expect(wrapper.emitted('update:show')?.at(-1)).toEqual([false])
  })

  it('lets the user override the account for this send only', async () => {
    mocks.draft.mockResolvedValue(draft())
    mocks.send.mockResolvedValue({
      data: { data: { confirmed: true, email: { execution: 'queue', job_id: 'j' } } },
    })
    const wrapper = await mountDialog()

    const select = wrapper.find('[data-test="email-gate-account"]')
    // starts with the account of the draft (template / default)
    expect((select.element as HTMLSelectElement).value).toBe('4')
    await select.setValue(9)
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(mocks.send.mock.calls[0]![0].body.account_id).toBe(9)
  })

  it('confirms without a mail when the user unticks sending', async () => {
    mocks.draft.mockResolvedValue(draft())
    mocks.send.mockResolvedValue({ data: { data: { confirmed: true, email: null } } })
    const wrapper = await mountDialog()

    await wrapper.find('[data-test="email-gate-send-toggle"]').setValue(false)
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(mocks.send).toHaveBeenCalledWith({
      path: { gate: 'outbound_order', record_code: 'OP1' },
      body: { send_email: false },
    })
  })

  it('only confirms when the gate does not apply and says why', async () => {
    mocks.draft.mockResolvedValue(draft({ applies: false, reason: 'Odesílání je vypnuté.' }))
    mocks.send.mockResolvedValue({ data: { data: { confirmed: true, email: null } } })
    const wrapper = await mountDialog()

    expect(wrapper.find('[data-test="email-gate-skipped"]').text()).toContain('vypnuté')
    expect(wrapper.find('[data-test="email-gate-to"]').exists()).toBe(false)
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(mocks.send.mock.calls[0]![0].body).toEqual({ send_email: false })
  })

  it('warns when the SMTP server is missing and links to its settings', async () => {
    mocks.draft.mockResolvedValue(draft({ smtp_configured: false }))
    const wrapper = await mountDialog()

    expect(wrapper.find('[data-test="email-gate-no-smtp"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="email-gate-to"]').exists()).toBe(false)
  })

  it('offers no submit for a mail-only gate that does not apply', async () => {
    mocks.draft.mockResolvedValue(
      draft({ gate: 'delivery_note', confirms: false, applies: false, reason: 'Ne osobní odběr.' }),
    )
    const wrapper = await mountDialog('delivery_note')

    expect(wrapper.find('[data-test="email-gate-submit"]').exists()).toBe(false)
  })

  it('does not close when the send fails', async () => {
    mocks.draft.mockResolvedValue(draft())
    mocks.send.mockResolvedValue({ data: undefined })
    const wrapper = await mountDialog()

    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.emitted('done')).toBeUndefined()
    expect(wrapper.emitted('update:show')).toBeUndefined()
  })

  it('opens the rendered PDF in a new window', async () => {
    mocks.draft.mockResolvedValue(draft())
    mocks.startPdf.mockResolvedValue({ data: { data: { job_id: 'j1' } } })
    mocks.getPdf.mockResolvedValue({
      data: { data: { state: 'succeeded', url: 'http://x/media/rendered-pdfs/a.pdf' } },
    })
    const tab = { location: { href: '' }, close: vi.fn() }
    const open = vi.spyOn(window, 'open').mockReturnValue(tab as unknown as Window)
    const wrapper = await mountDialog()

    await wrapper.find('[data-test="email-gate-attachment"]').trigger('click')
    await vi.waitFor(() => expect(tab.location.href).toContain('rendered-pdfs/a.pdf'))

    expect(mocks.startPdf).toHaveBeenCalledWith({
      body: { kind: 'gate_email', gate: 'outbound_order', record_code: 'OP1' },
    })
    open.mockRestore()
  })
})
