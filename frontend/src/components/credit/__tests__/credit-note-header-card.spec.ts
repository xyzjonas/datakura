import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import CreditNoteHeaderCard from '../CreditNoteHeaderCard.vue'

installQuasarPlugin()

const note = (overrides: Record<string, unknown> = {}) => ({
  code: 'DV202600001',
  state: 'waiting_for_confirmation',
  reason: 'Broken',
  note: null,
  confirmed_date: null,
  ...overrides,
})

const mountCard = (overrides: Record<string, unknown> = {}) =>
  mount(CreditNoteHeaderCard, {
    props: { note: note(overrides) as never },
    global: {
      stubs: {
        ForegroundPanel: {
          template: '<div><div data-test="panel-header"><slot name="header" /></div><slot /></div>',
        },
      },
    },
  })

describe('CreditNoteHeaderCard', () => {
  it('shows reason, confirmed date and a placeholder for an empty note', () => {
    const wrapper = mountCard({ state: 'confirmed', confirmed_date: '2026-01-02' })

    expect(wrapper.text()).toContain('Broken')
    expect(wrapper.text()).toContain('2026-01-02')
    expect(wrapper.text()).toContain('Bez poznámky')
  })

  it('has no confirmed date field while waiting and saves it empty', async () => {
    const wrapper = mountCard()
    await wrapper.get('[data-test="edit-header"]').trigger('click')
    await wrapper.get('[data-test="reason"]').setValue('Wrong size')

    expect(wrapper.find('[data-test="confirmed-date"]').exists()).toBe(false)
    await wrapper.get('[data-test="save-header"]').trigger('click')

    expect(wrapper.emitted('save')).toEqual([
      [{ reason: 'Wrong size', note: '', confirmed_date: null }],
    ])
  })

  it('requires the confirmed date of a confirmed note', async () => {
    const wrapper = mountCard({ state: 'confirmed', confirmed_date: '2026-01-02' })
    await wrapper.get('[data-test="edit-header"]').trigger('click')

    await wrapper.get('[data-test="confirmed-date"]').setValue('')

    expect(wrapper.get('[data-test="save-header"]').attributes('disabled')).toBeDefined()
  })

  it.each(['waiting_for_confirmation', 'confirmed', 'rejected'])(
    'renders the title and edit button in the panel header (%s)',
    (state) => {
      const wrapper = mountCard({ state })
      const header = wrapper.get('[data-test="panel-header"]')

      expect(header.text()).toContain('ÚDAJE DOBROPISU')
      expect(header.find('[data-test="edit-header"]').exists()).toBe(true)
    },
  )

  it('hides the header edit button while editing but keeps the title', async () => {
    const wrapper = mountCard()
    await wrapper.get('[data-test="edit-header"]').trigger('click')

    const header = wrapper.get('[data-test="panel-header"]')
    expect(header.text()).toContain('ÚDAJE DOBROPISU')
    expect(wrapper.find('[data-test="edit-header"]').exists()).toBe(false)
  })
})
