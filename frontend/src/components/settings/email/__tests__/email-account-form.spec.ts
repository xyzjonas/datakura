import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { Notify } from 'quasar'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import EmailAccountForm from '../EmailAccountForm.vue'

installQuasarPlugin({ plugins: { Notify } })

const mocks = vi.hoisted(() => ({
  update: vi.fn(),
  create: vi.fn(),
  remove: vi.fn(),
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesEmailUpdateEmailAccount: mocks.update,
  warehouseApiRoutesEmailCreateEmailAccount: mocks.create,
  warehouseApiRoutesEmailDeleteEmailAccount: mocks.remove,
}))
vi.mock('@/composables/use-api', () => ({
  useApi: () => ({ onResponse: (res: { data?: unknown }) => res }),
}))

const account = {
  id: 7,
  name: 'Main',
  host: 'smtp.example.com',
  port: 587,
  username: '',
  has_password: false,
  security: 'starttls',
  timeout: 30,
  from_email: 'sklad@example.com',
  from_name: '',
  reply_to: '',
  is_default: false,
  is_configured: true,
}

const mountForm = (overrides: Record<string, unknown> | null = {}) =>
  mount(EmailAccountForm, {
    props: { modelValue: overrides === null ? null : ({ ...account, ...overrides } as never) },
    attachTo: document.body,
  })

describe('EmailAccountForm', () => {
  beforeEach(() => {
    Object.values(mocks).forEach((mock) => mock.mockReset())
    mocks.update.mockResolvedValue({ data: { data: account } })
    mocks.create.mockResolvedValue({ data: account })
    mocks.remove.mockResolvedValue({ data: { data: null } })
  })

  it.each([
    ['name', { name: '' }, 'email-name'],
    ['host', { host: '' }, 'email-host'],
    ['sender', { from_email: '' }, 'email-from-email'],
    ['port', { port: null }, 'email-port'],
  ])('blocks submit and flags an empty %s', async (_name, overrides, testId) => {
    const wrapper = mountForm(overrides)
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(mocks.update).not.toHaveBeenCalled()
    const field = wrapper.find(`[data-test="${testId}"]`).element.closest('.q-field')
    expect(field?.classList.contains('q-field--error')).toBe(true)
    wrapper.unmount()
  })

  it('updates an existing account through its id and tells the parent', async () => {
    const wrapper = mountForm({ name: 'Renamed' })
    // untouched form: nothing to save yet
    expect(wrapper.find('[data-test="email-save"]').attributes('disabled')).toBeDefined()
    await wrapper.find('[data-test="email-host"]').setValue('mx.example.com')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(mocks.update).toHaveBeenCalledOnce()
    expect(mocks.update.mock.calls[0]![0].path).toEqual({ account_id: 7 })
    expect(mocks.update.mock.calls[0]![0].body.host).toBe('mx.example.com')
    // no password typed = not sent = kept
    expect(mocks.update.mock.calls[0]![0].body).not.toHaveProperty('password')
    expect(wrapper.emitted('changed')).toHaveLength(1)
    wrapper.unmount()
  })

  it('creates a new account when there is no model', async () => {
    const wrapper = mountForm(null)
    await wrapper.find('[data-test="email-name"]').setValue('New')
    await wrapper.find('[data-test="email-host"]').setValue('smtp.example.com')
    await wrapper.find('[data-test="email-from-email"]').setValue('a@example.com')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(mocks.create).toHaveBeenCalledOnce()
    expect(mocks.create.mock.calls[0]![0].body.name).toBe('New')
    expect(mocks.update).not.toHaveBeenCalled()
    expect(wrapper.emitted('created')).toEqual([[7]])
    wrapper.unmount()
  })

  it('deletes the account and tells the parent', async () => {
    const wrapper = mountForm()
    await wrapper.find('[data-test="email-delete"]').trigger('click')
    await flushPromises()

    expect(mocks.remove).toHaveBeenCalledWith({ path: { account_id: 7 } })
    expect(wrapper.emitted('changed')).toHaveLength(1)
    wrapper.unmount()
  })

  it('does not offer delete for a new account', () => {
    const wrapper = mountForm(null)

    expect(wrapper.find('[data-test="email-delete"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it.each([
    ['unchanged', {}, 'uloženo', true],
    ['edited', { name: 'Other' }, 'uložit', false],
  ])('shows the save button of an %s account', async (_name, edit, label, disabled) => {
    const wrapper = mountForm()
    if ('name' in edit) await wrapper.find('[data-test="email-name"]').setValue('Other')

    const button = wrapper.find('[data-test="email-save"]')
    expect(button.text()).toContain(label)
    expect(button.attributes('disabled') !== undefined).toBe(disabled)
    expect(wrapper.emitted('update:dirty')?.at(-1) ?? [false]).toEqual([!disabled])
    wrapper.unmount()
  })

  const stateOf = (wrapper: ReturnType<typeof mountForm>) =>
    wrapper.find('[data-test="email-password-state"]').attributes('data-state')

  it.each([
    ['stored', { has_password: true }, 'stored', 'Uloženo – nechte prázdné pro ponechání'],
    ['unset', { has_password: false }, 'unset', 'Heslo nenastaveno'],
    ['new account', null, 'unset', 'Heslo nenastaveno'],
  ])('shows the %s password state', (_name, overrides, state, hint) => {
    const wrapper = mountForm(overrides)

    expect(stateOf(wrapper)).toBe(state)
    expect(wrapper.text()).toContain(hint)
    wrapper.unmount()
  })

  it('shows a masked placeholder only when a password is stored', () => {
    const stored = mountForm({ has_password: true })
    const unset = mountForm({ has_password: false })

    expect(stored.find('[data-test="email-password"]').attributes('placeholder')).toBe('••••••••')
    expect(unset.find('[data-test="email-password"]').attributes('placeholder')).toBeUndefined()
    stored.unmount()
    unset.unmount()
  })

  it.each([true, false])('switches to replace when typing (stored=%s) and back', async (stored) => {
    const wrapper = mountForm({ has_password: stored })
    const input = wrapper.find('[data-test="email-password"]')
    await input.setValue('secret')
    expect(stateOf(wrapper)).toBe('replace')
    expect(wrapper.text()).toContain('Bude nahrazeno novým heslem')

    await input.setValue('')
    expect(stateOf(wrapper)).toBe(stored ? 'stored' : 'unset')
    wrapper.unmount()
  })

  it('toggles the delete-pending state', async () => {
    const wrapper = mountForm({ has_password: true })
    const button = wrapper.find('[data-test="email-clear-password"]')
    await button.trigger('click')
    expect(stateOf(wrapper)).toBe('clear')
    expect(wrapper.text()).toContain('Uložené heslo bude smazáno')

    await button.trigger('click')
    expect(stateOf(wrapper)).toBe('stored')
    wrapper.unmount()
  })

  it('resets the password state when switching account', async () => {
    const wrapper = mountForm({ has_password: true })
    await wrapper.find('[data-test="email-clear-password"]').trigger('click')
    expect(stateOf(wrapper)).toBe('clear')

    await wrapper.setProps({ modelValue: { ...account, id: 8, has_password: false } as never })
    expect(stateOf(wrapper)).toBe('unset')
    wrapper.unmount()
  })
})
