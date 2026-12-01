// @vitest-environment node
import { describe, expect, it } from 'vitest'
import { decodeApiPath, describeWrite, extractFailureMessage, parseJsonBody } from '../describe'

describe('describeWrite', () => {
  it('describes a putaway with item, order, location and amount', () => {
    const d = describeWrite('POST', '/api/v1/warehouse/orders-incoming/IN-7/items/42/putaway', {
      new_location_code: 'A-01-02',
      amount: '5',
    })
    expect(d.title).toContain('42')
    expect(d.title).toContain('IN-7')
    expect(d.title).toContain('A-01-02')
    expect(d.title).toContain('množství 5')
    expect(d.fixHint).toContain('A-01-02')
    expect(d.subjects).toEqual(['warehouse-order:IN-7', 'inbound-item:42'])
  })

  it('describes picking (assign) with the warehouse item', () => {
    const d = describeWrite(
      'POST',
      '/api/v1/warehouse/orders-outgoing/OUT-1/order-items/9/assign',
      {
        warehouse_item_id: 77,
      },
    )
    expect(d.title).toContain('77')
    expect(d.title).toContain('OUT-1')
    expect(d.subjects).toEqual(
      expect.arrayContaining(['warehouse-order:OUT-1', 'outbound-item:9', 'warehouse-item:77']),
    )
  })

  it.each([
    [{ item_id: 5, new_location_code: 'B1', warehouse_order_code: 'IN-2' }, 'B1'],
    [{ item_id: 5, location_to_code: 'C3' }, 'C3'],
  ])('describes a movement %j', (body, location) => {
    const d = describeWrite('POST', '/api/v1/warehouse/movement', body)
    expect(d.title).toContain('5')
    expect(d.title).toContain(location)
    expect(d.subjects).toContain('warehouse-item:5')
  })

  it('tolerates missing / odd bodies', () => {
    const d = describeWrite(
      'POST',
      '/api/v1/warehouse/orders-incoming/IN-7/items/42/putaway',
      undefined,
    )
    expect(d.title).toContain('?')
  })

  it.each([
    ['PUT', '/api/v1/products/ABC', 'Úprava'],
    ['DELETE', '/api/v1/orders/O-1/items/2', 'Smazání'],
    ['POST', '/api/v1/groups', 'Vytvoření'],
    ['PATCH', '/api/v1/products/ABC/base-price?x=1', 'Úprava'],
  ])('falls back to a generic description for %s %s', (method, path, verb) => {
    const d = describeWrite(method, path, undefined)
    expect(d.title).toContain(verb)
    expect(d.title).toContain(method)
    expect(d.fixHint).toBeTruthy()
  })
})

describe('decodeApiPath', () => {
  it('undoes the double encoding', () => {
    expect(decodeApiPath('/api/v1/products/AB%252F12')).toBe('/api/v1/products/AB/12')
  })
  it('does not throw on broken escapes', () => {
    expect(decodeApiPath('/api/v1/100%')).toBe('/api/v1/100%')
  })
})

describe('parseJsonBody', () => {
  const buf = (text: string) => new TextEncoder().encode(text).buffer as ArrayBuffer
  it.each([
    [null, undefined],
    [buf(''), undefined],
    [buf('not json'), undefined],
    [buf('[1,2]'), undefined],
    [buf('{"a":1}'), { a: 1 }],
  ])('%j', (input, expected) => {
    expect(parseJsonBody(input)).toEqual(expected)
  })
})

describe('extractFailureMessage', () => {
  it.each([
    [
      500,
      'Server Error',
      JSON.stringify({ error: { error_code: 'WAREHOUSE_0001', exception: 'Item is gone' } }),
      'WAREHOUSE_0001 - Item is gone',
    ],
    [400, 'Bad Request', JSON.stringify({ message: 'Nope' }), 'Nope'],
    [
      422,
      'Unprocessable',
      JSON.stringify({ detail: [{ loc: ['body', 'amount'], msg: 'must be positive' }] }),
      'amount: must be positive',
    ],
    [404, 'Not Found', JSON.stringify({ detail: 'Not Found' }), 'Not Found'],
    [500, 'Server Error', '<html>boom</html>', '500 Server Error'],
    [401, '', '', 'přihlášení vypršelo'],
    [403, 'Forbidden', '', 'přístup odepřen'],
  ])('%s %s', (status, statusText, body, expected) => {
    expect(extractFailureMessage(status, statusText, body)).toContain(expected)
  })
})
