import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import type { DocumentTargetSchema } from '@/client'
import TemplatesImportDialog from '../TemplatesImportDialog.vue'

const targets: DocumentTargetSchema[] = [
  { target: 'offer', label: 'Nabídka', is_default: false },
  { target: 'issue_note', label: 'Výdejka', is_default: true },
]

const mountDialog = (loading = false) =>
  mount(TemplatesImportDialog, {
    props: { modelValue: true, targets, fileName: 'templates.zip', loading },
    global: {
      stubs: {
        // renders inline instead of teleporting
        QDialog: { template: '<div><slot /></div>' },
        ...Object.fromEntries(
          ['QCard', 'QCardSection', 'QCardActions', 'QList', 'QItem', 'QItemSection', 'QBadge'].map(
            (name) => [name, { template: '<div><slot /></div>' }],
          ),
        ),
        QBtn: {
          props: ['disable', 'loading'],
          emits: ['click'],
          template: '<button :disabled="disable" @click="$emit(\'click\')" />',
        },
      },
    },
  })

describe('TemplatesImportDialog', () => {
  it('lists the documents to import and marks the ones that get overwritten', () => {
    const items = mountDialog().findAll('[data-test="import-item"]')

    expect(items).toHaveLength(2)
    expect(items[0]!.text()).toContain('Nabídka')
    expect(items[0]!.text()).toContain('přepíše')
    expect(items[1]!.text()).toContain('Výdejka')
    expect(items[1]!.text()).toContain('nový')
  })

  it('emits confirm', async () => {
    const wrapper = mountDialog()

    await wrapper.find('[data-test="import-confirm"]').trigger('click')

    expect(wrapper.emitted('confirm')).toHaveLength(1)
  })

  it('closes on cancel without confirming', async () => {
    const wrapper = mountDialog()

    await wrapper.find('[data-test="import-cancel"]').trigger('click')

    expect(wrapper.emitted('update:modelValue')).toEqual([[false]])
    expect(wrapper.emitted('confirm')).toBeUndefined()
  })

  it('cannot be cancelled while importing', () => {
    expect(
      mountDialog(true).find('[data-test="import-cancel"]').attributes('disabled'),
    ).toBeDefined()
  })
})
