import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import RichTextEditor from '../RichTextEditor.vue'

const QEditorStub = {
  props: ['toolbar', 'definitions', 'modelValue'],
  template: '<div />',
}

const mountEditor = () =>
  mount(RichTextEditor, {
    props: { modelValue: '<p>x</p>' },
    global: { stubs: { 'q-editor': QEditorStub } },
  })

describe('RichTextEditor', () => {
  it('offers a text style dropdown with paragraph and headings', () => {
    const editor = mountEditor().findComponent(QEditorStub)
    const toolbar = editor.props('toolbar') as unknown[][]
    const dropdown = toolbar.flat().find((item) => typeof item === 'object') as {
      options: string[]
    }

    expect(dropdown.options).toEqual(['p', 'h2', 'h3'])
  })

  it('keeps link and remove-format buttons so links can be removed', () => {
    const editor = mountEditor().findComponent(QEditorStub)
    const buttons = (editor.props('toolbar') as unknown[][]).flat()

    expect(buttons).toContain('link')
    expect(buttons).toContain('removeFormat')
  })
})
