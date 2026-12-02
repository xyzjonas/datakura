import type { LabelPageSchema, LayoutFieldSchema } from '@/client'

/** The label layout as the API returns it: the page is always complete, a section is a list of lines. */
export interface LabelLayout {
  page: Required<LabelPageSchema>
  top: LayoutFieldSchema[]
  middle: LayoutFieldSchema[]
  bottom: LayoutFieldSchema[]
}

export type LabelSectionName = 'top' | 'middle' | 'bottom'
