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
  ARES_0001: { title: 'Neplatné IČO', caption: 'IČO musí mít 8 číslic a platný kontrolní součet.' },
  ARES_0002: { title: 'Firma nenalezena', caption: 'IČO nebylo v registru ARES nalezeno.' },
  ARES_0003: {
    title: 'ARES je nedostupný',
    caption: 'Registr ARES neodpovídá, zkuste to později nebo údaje vyplňte ručně.',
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
  WAR_0013: {
    title: 'Objednávku nelze zrušit',
    caption: 'Zboží již bylo vychystáno. Použijte vratku.',
  },
  WAR_0014: { title: 'Neplatná korekce zásob' },
  WAR_0015: { title: 'Korekci zásob nelze provést' },
  // the caption is the specific reason sent by the backend
  TEMPLATE_0001: { title: 'Neplatný vzhled dokladu' },
  TEMPLATE_0002: { title: 'Neplatný archiv šablon' },
  BACKUP_0001: { title: 'Neplatný soubor zálohy nastavení' },
}

export const REQUIREMENT_MISMATCH_CODE = 'WAR_0005'

/** inline (Czech) messages for scan-driven pick errors, by backend error code */
export const PICK_ERROR_MESSAGES: Record<string, string> = {
  WAR_0005:
    'Tato položka nesplňuje požadavky řádku (produkt/šarže/certifikát/obal). Naskenujte jinou.',
  WAR_0007:
    'Tato položka není navržená pro tento řádek (pořadí vychystávání). Naskenujte navrženou.',
  WAR_0008: 'Tato položka je rezervována pro jinou objednávku. Naskenujte jinou.',
  WAR_0009: 'Tato položka je již přiřazena k jinému řádku. Naskenujte jinou.',
  WAR_0010: 'Tato položka má jiný typ obalu, než řádek vyžaduje. Naskenujte jinou.',
  WAR_0011: 'Tato položka má jinou šarži, než řádek vyžaduje. Naskenujte jinou.',
}

/** Czech inline message for a failed pick response, undefined for unrelated errors (toast them) */
export const getPickErrorMessage = (response: { error?: unknown }): string | undefined => {
  const code = getErrorCode(response)
  return code ? PICK_ERROR_MESSAGES[code] : undefined
}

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
