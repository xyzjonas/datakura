import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'

import EmailAccountSelect from '@/components/email/EmailAccountSelect.vue'

vi.mock('@/composables/use-email-accounts', async () => {
  const { ref } = await import('vue')
  return {
    useEmailAccounts: () => ({
      accounts: ref([
        { id: 1, name: 'Main', from_email: 'a@x.cz', is_default: true },
        { id: 2, name: 'No address', from_email: '', is_default: false },
      ]),
      loading: ref(false),
      reload: vi.fn(),
    }),
  }
})

const stubs = {
  'q-select': {
    props: ['modelValue', 'options'],
    template: '<div :data-options="JSON.stringify(options)" />',
  },
}

const optionsOf = (allowDefault: boolean) => {
  const wrapper = mount(EmailAccountSelect, {
    props: { modelValue: null, allowDefault },
    global: { stubs },
  })
  return JSON.parse(wrapper.find('div').attributes('data-options')!)
}

describe('EmailAccountSelect', () => {
  it('lists the accounts with their sender address', () => {
    expect(optionsOf(false)).toEqual([
      { label: 'Main (a@x.cz)', value: 1 },
      { label: 'No address', value: 2 },
    ])
  })

  it('offers the default account as an empty choice when asked to', () => {
    const [first, ...rest] = optionsOf(true)

    expect(first).toEqual({ label: 'Výchozí účet - Main', value: null })
    expect(rest).toHaveLength(2)
  })
})
