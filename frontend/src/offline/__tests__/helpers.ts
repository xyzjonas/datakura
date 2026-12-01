import type { NewWrite } from '../ledger'

export const write = (over: Partial<NewWrite> & { id: string }): NewWrite => ({
  method: 'POST',
  url: 'http://localhost/api/v1/warehouse/orders-incoming/IN-1/items/3/putaway',
  headers: [
    ['content-type', 'application/json'],
    ['x-csrftoken', 'tok'],
  ],
  body: new TextEncoder().encode(JSON.stringify({ new_location_code: 'A1' })).buffer as ArrayBuffer,
  ...over,
})
