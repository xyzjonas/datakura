import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import type { LabelPreviewSchema } from '@/client'
import LabelPreview from '../LabelPreview.vue'

const preview = (over: Partial<LabelPreviewSchema> = {}): LabelPreviewSchema => ({
  svg: '<svg xmlns="http://www.w3.org/2000/svg"><text>Šroub &amp; co</text></svg>',
  zpl: '^XA\n^XZ',
  width_dots: 799,
  height_dots: 400,
  warnings: [],
  ...over,
})

const mountPreview = (props: Record<string, unknown>) =>
  mount(LabelPreview, {
    props: { dpi: 203, ...props },
    global: {
      stubs: {
        QInnerLoading: true,
        QBanner: { template: '<div data-test="warnings"><slot /></div>' },
        QExpansionItem: { template: '<div><slot /></div>' },
      },
    },
  })

describe('LabelPreview', () => {
  it('asks for a document when there is nothing to show', () => {
    const wrapper = mountPreview({})

    expect(wrapper.find('[data-test="label-image"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('Vyberte doklad')
  })

  it('reports a failed render', () => {
    expect(mountPreview({ failed: true }).text()).toContain('nepodařilo načíst')
  })

  it('shows the label in its true size (96 CSS px per inch)', () => {
    const img = mountPreview({ preview: preview() }).find('[data-test="label-image"]')

    // 100 mm @ 203 dpi = 799 dots = 3.936 in = ~377.8 px
    expect(Number(img.attributes('width'))).toBeCloseTo((799 * 96) / 203, 5)
    expect(Number(img.attributes('height'))).toBeCloseTo((400 * 96) / 203, 5)
  })

  it('scales with the resolution', () => {
    const img = mountPreview({
      preview: preview({ width_dots: 1181, height_dots: 591 }),
      dpi: 300,
    }).find('[data-test="label-image"]')

    expect(Number(img.attributes('width'))).toBeCloseTo((1181 * 96) / 300, 5)
  })

  it('renders the SVG as an image (never inlined, so no scripts)', () => {
    const wrapper = mountPreview({ preview: preview({ svg: '<svg><script>x()</script></svg>' }) })
    const src = wrapper.find('[data-test="label-image"]').attributes('src')!

    expect(src.startsWith('data:image/svg+xml;charset=utf-8,')).toBe(true)
    expect(decodeURIComponent(src.split(',')[1]!)).toBe('<svg><script>x()</script></svg>')
    expect(wrapper.find('script').exists()).toBe(false)
    expect(wrapper.html()).not.toContain('<script')
  })

  it('lists the warnings of the print', () => {
    const wrapper = mountPreview({
      preview: preview({ warnings: ['Text byl zkrácen', 'Kód se nevejde'] }),
    })

    expect(wrapper.find('[data-test="warnings"]').text()).toContain('Text byl zkrácen')
    expect(wrapper.find('[data-test="warnings"]').text()).toContain('Kód se nevejde')
  })

  it('shows no warning box when all is fine, and the ZPL as text', () => {
    const wrapper = mountPreview({ preview: preview() })

    expect(wrapper.find('[data-test="warnings"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="zpl"]').text()).toBe('^XA\n^XZ')
  })
})
