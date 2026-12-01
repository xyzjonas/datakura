import type { LabelPageSchema, LayoutFieldSchema } from '@/client'

/** The label layout as the API returns it: the page is always complete, a line may be off. */
export interface LabelLayout {
  page: Required<LabelPageSchema>
  top: LayoutFieldSchema | null
  middle: LayoutFieldSchema | null
  bottom: LayoutFieldSchema | null
}

export type LabelLineName = 'top' | 'middle' | 'bottom'
