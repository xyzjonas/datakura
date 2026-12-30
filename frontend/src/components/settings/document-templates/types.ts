import type {
  FooterBlockSchema,
  HeaderBlockSchema,
  ItemsBlockSchema,
  OrderHeaderBlockSchema,
  PageSchema,
  PaginationSchema,
  PartyBlockSchema,
  ReportBlockSchema,
  ShipToBlockSchema,
  SignatureBlockSchema,
  TextBlockSchema,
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
  ship_to: Required<ShipToBlockSchema>
  footer: Required<FooterBlockSchema>
  pagination: Required<PaginationSchema>
  page: Required<PageSchema>
  when_where: Required<WhenWhereBlockSchema>
  report: Required<ReportBlockSchema>
  signature: Required<SignatureBlockSchema>
  text_top: Required<TextBlockSchema>
  text_bottom: Required<TextBlockSchema>
}
