import {
  warehouseApiRoutesInboundOrdersSetInboundOrderItemCertification,
  type InboundOrderItemSchema,
} from '@/client'
import { useApi } from '@/composables/use-api'
import {
  certificationDraftToBody,
  multipartRequestOptions,
  type CertificationDraft,
} from './certification-upload'

/** Attaches the certificate of a draft to an existing order row (a no-op for incomplete drafts). */
export const useItemCertification = () => {
  const { onResponse } = useApi()

  return async (
    orderCode: string,
    item: InboundOrderItemSchema,
    draft: CertificationDraft | null,
  ): Promise<InboundOrderItemSchema> => {
    const body = draft ? certificationDraftToBody(draft) : null
    if (!body) {
      return item
    }
    const res = await warehouseApiRoutesInboundOrdersSetInboundOrderItemCertification({
      path: { order_code: orderCode, item_index: item.index },
      body,
      ...multipartRequestOptions,
    })
    return onResponse(res)?.data ?? item
  }
}
