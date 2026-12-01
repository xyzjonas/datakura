import type { LedgerEntry } from '@/offline/types'

export const entry = (over: Partial<LedgerEntry> & { id: string }): LedgerEntry => ({
  createdAt: 1_700_000_000_000,
  method: 'POST',
  url: 'http://localhost/api/v1/warehouse/orders-incoming/IN-1/items/3/putaway',
  path: '/api/v1/warehouse/orders-incoming/IN-1/items/3/putaway',
  headers: [],
  body: new TextEncoder().encode('{"new_location_code":"A1"}').buffer as ArrayBuffer,
  title: 'Uskladnění položky 3 příjemky IN-1 na lokaci A1',
  fixHint: 'Uskladněte položku ručně.',
  subjects: ['warehouse-order:IN-1', 'inbound-item:3'],
  status: 'queued',
  attempts: 1,
  events: [{ at: 1_700_000_000_000, type: 'queued', detail: 'timeout' }],
  ...over,
})
