import type {
  FooterBlockSchema,
  HeaderBlockSchema,
  ItemsBlockSchema,
  OrderHeaderBlockSchema,
  PageSchema,
  PaginationSchema,
  PartyBlockSchema,
  ReportBlockSchema,
  SignatureBlockSchema,
  WhenWhereBlockSchema,
} from '@/client'

/** The layout as the API returns it: every block and each of its options is present. */
export interface DocumentLayout {
  header: Required<HeaderBlockSchema>
  supplier: Required<PartyBlockSchema>
  customer: Required<PartyBlockSchema>
  items: Required<Omit<ItemsBlockSchema, 'order_header'>> & {
    order_header: Required<OrderHeaderBlockSchema>
  }
  footer: Required<FooterBlockSchema>
  pagination: Required<PaginationSchema>
  page: Required<PageSchema>
  when_where: Required<WhenWhereBlockSchema>
  report: Required<ReportBlockSchema>
  signature: Required<SignatureBlockSchema>
}
