/**
 * Human description of a write: what it does, what it touches and how to fix it by hand when
 * it was rejected on replay. Keyed on the API path, unknown writes get a generic description.
 */

export interface WriteDescription {
  title: string
  fixHint: string
  subjects: string[]
}

type Body = Record<string, unknown>

const API_PREFIX = '/api/v1/'

function safeDecode(value: string): string {
  try {
    return decodeURIComponent(value)
  } catch {
    return value
  }
}

/** API paths are encoded twice (see encode-api-path.ts) */
export function decodeApiPath(pathname: string): string {
  return safeDecode(safeDecode(pathname))
}

export function parseJsonBody(body: ArrayBuffer | null): Body | undefined {
  if (!body || body.byteLength === 0) return undefined
  try {
    const parsed: unknown = JSON.parse(new TextDecoder().decode(body))
    return typeof parsed === 'object' && parsed && !Array.isArray(parsed)
      ? (parsed as Body)
      : undefined
  } catch {
    return undefined
  }
}

const str = (value: unknown): string | undefined =>
  typeof value === 'string' || typeof value === 'number' ? String(value) : undefined

const GENERIC_FIX =
  'Zkontrolujte aktuální stav záznamu v aplikaci a podle vstupů požadavku níže změnu proveďte ručně.'

interface Rule {
  method: string
  pattern: RegExp
  describe: (match: RegExpMatchArray, body: Body | undefined) => { title: string; fixHint: string }
}

const RULES: Rule[] = [
  {
    method: 'POST',
    pattern: /^warehouse\/orders-incoming\/([^/]+)\/items\/([^/]+)\/putaway$/,
    describe: ([, order, item], body) => {
      const location = str(body?.new_location_code) ?? '?'
      const amount = str(body?.amount)
      return {
        title: `Uskladnění položky ${item} příjemky ${order} na lokaci ${location}${amount ? ` (množství ${amount})` : ''}`,
        fixHint: `Otevřete příjemku ${order}, najděte položku ${item} a uskladněte ji na lokaci ${location}${amount ? ` v množství ${amount}` : ''}. Pokud už je uskladněna, ověřte, že fyzicky leží na správné lokaci.`,
      }
    },
  },
  {
    method: 'POST',
    pattern: /^warehouse\/orders-outgoing\/([^/]+)\/order-items\/([^/]+)\/assign$/,
    describe: ([, order, item], body) => {
      const warehouseItem = str(body?.warehouse_item_id) ?? '?'
      const amount = str(body?.amount)
      return {
        title: `Vychystání: skladová položka ${warehouseItem} přiřazena k položce ${item} výdejky ${order}${amount ? ` (množství ${amount})` : ''}`,
        fixHint: `Otevřete výdejku ${order} a ručně přiřaďte skladovou položku ${warehouseItem} k položce ${item}${amount ? ` v množství ${amount}` : ''}. Zboží je fyzicky vychystané, ale systém o tom neví.`,
      }
    },
  },
  {
    method: 'POST',
    pattern: /^warehouse\/movement$/,
    describe: (_, body) => {
      const item = str(body?.item_id) ?? '?'
      const location = str(body?.new_location_code ?? body?.location_to_code) ?? '?'
      return {
        title: `Přesun skladové položky ${item} na lokaci ${location}`,
        fixHint: `Najděte skladovou položku ${item} a ručně ji přesuňte na lokaci ${location} (zkontrolujte, kde leží fyzicky i kde ji vede systém).`,
      }
    },
  },
  {
    method: 'POST',
    pattern: /^warehouse\/orders-incoming\/([^/]+)\/order-items\/([^/]+)\/track$/,
    describe: ([, order, item]) => ({
      title: `Evidence přijatého zboží položky ${item} příjemky ${order}`,
      fixHint: `Otevřete příjemku ${order}, u položky ${item} znovu zadejte přijaté kusy / šarže (viz vstupy požadavku).`,
    }),
  },
  {
    method: 'POST',
    pattern: /^warehouse\/orders-(incoming|outgoing)\/([^/]+)\/transition$/,
    describe: ([, direction, order], body) => {
      const kind = direction === 'incoming' ? 'příjemky' : 'výdejky'
      const state = str(body?.state)
      return {
        title: `Změna stavu ${kind} ${order}${state ? ` na ${state}` : ''}`,
        fixHint: `Otevřete ${kind === 'příjemky' ? 'příjemku' : 'výdejku'} ${order} a stav změňte ručně.`,
      }
    },
  },
  {
    method: 'POST',
    pattern: /^warehouse\/orders-(incoming|outgoing)\/([^/]+)\/offload$/,
    describe: ([, direction, order]) => ({
      title: `Vyčlenění položek z ${direction === 'incoming' ? 'příjemky' : 'výdejky'} ${order} do podřízeného dokladu`,
      fixHint: `Otevřete doklad ${order} a položky z požadavku (viz vstupy níže) vyčleňte ručně.`,
    }),
  },
]

const VERBS: Record<string, string> = {
  POST: 'Vytvoření / akce',
  PUT: 'Úprava',
  PATCH: 'Úprava',
  DELETE: 'Smazání',
}

export function extractSubjects(path: string, body: Body | undefined): string[] {
  const subjects = new Set<string>()
  const order = path.match(/orders-(?:incoming|outgoing)\/([^/]+)/)
  if (order) subjects.add(`warehouse-order:${order[1]}`)
  const orderCode = str(body?.warehouse_order_code)
  if (orderCode) subjects.add(`warehouse-order:${orderCode}`)
  // item ids are only unique per table, hence the direction in the tag
  const warehouseOrderItem = path.match(
    /orders-(incoming|outgoing)\/[^/]+\/(?:order-)?items\/([^/]+)/,
  )
  if (warehouseOrderItem) {
    subjects.add(
      `${warehouseOrderItem[1] === 'incoming' ? 'inbound' : 'outbound'}-item:${warehouseOrderItem[2]}`,
    )
  }
  const warehouseItem = str(body?.item_id) ?? str(body?.warehouse_item_id)
  if (warehouseItem && /warehouse\/(movement|orders-outgoing)/.test(path)) {
    subjects.add(`warehouse-item:${warehouseItem}`)
  }
  return [...subjects]
}

/** `path` is the decoded API path including the `/api/v1/` prefix (query is ignored) */
export function describeWrite(
  method: string,
  path: string,
  body: Body | undefined,
): WriteDescription {
  const relative = (path.startsWith(API_PREFIX) ? path.slice(API_PREFIX.length) : path)
    .split('?')[0]
    .replace(/\/$/, '')
  const subjects = extractSubjects(relative, body)

  for (const rule of RULES) {
    const match = rule.method === method ? relative.match(rule.pattern) : null
    if (match) return { ...rule.describe(match, body), subjects }
  }
  return {
    title: `${VERBS[method] ?? method}: ${method} /${relative}`,
    fixHint: GENERIC_FIX,
    subjects,
  }
}

/** Turns an error response into the sentence shown to the user */
export function extractFailureMessage(
  status: number,
  statusText: string,
  bodyText: string,
): string {
  const base = `${status}${statusText ? ` ${statusText}` : ''}`
  try {
    const json: unknown = JSON.parse(bodyText)
    if (json && typeof json === 'object') {
      const record = json as Record<string, unknown>
      const error = record.error as Record<string, unknown> | null | undefined
      if (error && typeof error === 'object') {
        const parts = [str(error.error_code), str(error.exception), str(error.message)].filter(
          Boolean,
        )
        if (parts.length) return `${base}: ${parts.join(' - ')}`
      }
      if (typeof record.message === 'string' && record.message) return `${base}: ${record.message}`
      if (Array.isArray(record.detail)) {
        // django-ninja validation errors
        const issues = record.detail
          .map(
            (d: { loc?: unknown[]; msg?: string }) =>
              `${(d.loc ?? []).slice(1).join('.')}: ${d.msg}`,
          )
          .join('; ')
        return `${base}: neplatný požadavek (${issues})`
      }
      if (typeof record.detail === 'string') return `${base}: ${record.detail}`
    }
  } catch {
    // not JSON (e.g. an HTML 500 page)
  }
  if (status === 401) return `${base}: přihlášení vypršelo`
  if (status === 403)
    return `${base}: přístup odepřen (vypršelo přihlášení / CSRF, nebo chybí oprávnění)`
  return base
}
