import type { BaseResponse } from '@/client'
import { containsCustomError, isCustomError } from '@/components/type-guards/api-error-response'
import { useQuasar } from 'quasar'

// interface ResponseStub<D extends BaseResponse | undefined> {
//   data: D
//   error: unknown
//   request: Request
//   response: Response
// }

const ERROR_CODES: { [key: string]: { title: string; caption?: string } } = {
  PACKAGING_0001: {
    title: 'Chybné balení',
    caption: 'Položka nelze rozdělit do požadovaného balení beze zbytku!',
  },
  NOT_FOUND_0002: {
    title: 'Vlastní firma není nastavena',
    caption:
      'Jednoho ze zákazníků můžete označit jako „vlastní firmu“. Její údaje se pak automaticky předvyplní v objednávkách a na fakturách. Označíte ji na stránce detailu zákazníka.',
  },
  WAR_0006: {
    title: 'Produkt nelze rozbalit',
    caption: 'Vyberte celé balení.',
  },
  // the caption is the specific reason sent by the backend
  TEMPLATE_0001: { title: 'Neplatný vzhled dokladu' },
  TEMPLATE_0002: { title: 'Neplatný archiv šablon' },
  BACKUP_0001: { title: 'Neplatný soubor zálohy nastavení' },
}

export const REQUIREMENT_MISMATCH_CODE = 'WAR_0005'

export const REQUIREMENT_MISMATCH_MESSAGE =
  'Tato položka nesplňuje požadavky řádku (šarže/certifikát/obal). Naskenujte jinou.'

export const UNPACKING_DISABLED_CODE = 'WAR_0006'

export const unpackingDisabledMessage = (productCode: string): string =>
  `Produkt ${productCode} nelze rozbalit - vyberte celé balení.`

/** backend error code (e.g. WAR_0005) of a failed response, if it carries one */
export const getErrorCode = (response: { error?: unknown }): string | undefined =>
  containsCustomError(response.error) ? response.error.error.error_code : undefined

type ResponseStub<D> = (
  | {
      data: undefined
      error: unknown
    }
  | {
      data: D
      error: undefined
    }
) & {
  request: Request
  response: Response
}

export function isBaseResponse(obj: unknown | undefined): obj is BaseResponse {
  return typeof obj === 'object' && !!obj && 'success' in obj && 'message' in obj
}

export const useApi = () => {
  const $q = useQuasar()

  const onResponse = <D>(
    response: ResponseStub<D>,
    options?: { hideNotification?: boolean },
  ): D | undefined => {
    if (response.response.ok) {
      return response.data
    }
    console.info(response)
    const statusCode = response.response.status
    let message = 'Neočekávaná chyba, kontaktujte administrátora'
    let caption = response.response.statusText
    let type = 'negative'

    if (statusCode === 401) {
      message = 'Neautorizovaný přístup, prosím přihlašte se'
      type = 'warning'
    }

    // custom app error codes (handled exceptions)
    console.info(response.error)
    if (containsCustomError(response.error) && isCustomError(response.error.error)) {
      const localeVersion = ERROR_CODES[response.error.error.error_code]
      message = localeVersion?.title ?? response.error.error.error_code // todo: locale translate BE codes
      caption = localeVersion?.caption ?? `${response.error.error.exception}`
    }

    if (options?.hideNotification) {
      return undefined
    }
    $q.notify({
      message: message,
      caption: `${statusCode}: ${caption}`,
      type: type,
    })
    return undefined
  }

  return {
    onResponse,
  }
}
