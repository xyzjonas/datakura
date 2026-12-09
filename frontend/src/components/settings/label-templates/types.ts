import type { LabelPageSchema, LayoutFieldSchema } from '@/client'

/**
 * The label layout as the API returns it: the page is always complete, a section is a list of
 * lines. The top and bottom sections may be split in two columns: the list is then the left
 * column, `*_right` the right one.
 */
export interface LabelLayout {
  page: Required<LabelPageSchema>
  top: LayoutFieldSchema[]
  top_columns: boolean
  top_right: LayoutFieldSchema[]
  middle: LayoutFieldSchema[]
  bottom: LayoutFieldSchema[]
  bottom_columns: boolean
  bottom_right: LayoutFieldSchema[]
}
