import type { LabelPageSchema, LayoutFieldSchema } from '@/client'

export type SectionAlign = 'left' | 'center' | 'right' | 'between'

/** A row of the label: one or two columns of lines, aligned as a whole. */
export interface LabelSection {
  columns: LayoutFieldSchema[][]
  align: SectionAlign
}

/** The label layout as the API returns it: the page is always complete, then the sections top to bottom. */
export interface LabelLayout {
  page: Required<LabelPageSchema>
  sections: LabelSection[]
}
