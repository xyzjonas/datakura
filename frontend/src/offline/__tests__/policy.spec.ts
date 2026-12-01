// @vitest-environment node
import { describe, expect, it } from 'vitest'
import { isProtectedWrite, isTransientResponse } from '../policy'

describe('isProtectedWrite', () => {
  it.each([
    ['POST', '/api/v1/warehouse/orders-incoming/IN-1/items/3/putaway', true],
    ['POST', '/api/v1/warehouse/movement', true],
    ['PUT', '/api/v1/products/ABC', true],
    ['PATCH', '/api/v1/products/ABC/base-price', true],
    ['DELETE', '/api/v1/orders/O-1/items/2', true],
    ['post', '/api/v1/orders/O-1/transition', true],
    // reads are never protected
    ['GET', '/api/v1/warehouse/orders-incoming', false],
    ['HEAD', '/api/v1/products', false],
    ['OPTIONS', '/api/v1/products', false],
    // POSTs that change nothing / must not fire late
    ['POST', '/api/v1/auth/login', false],
    ['POST', '/api/v1/auth/logout', false],
    ['POST', '/api/v1/warehouse/barcode-lookup', false],
    ['POST', '/api/v1/packaging/preview-batch', false],
    ['POST', '/api/v1/document-templates/invoice/preview', false],
    ['POST', '/api/v1/document-templates/invoice/pdf', false],
    ['POST', '/api/v1/printers/print', false],
    ['POST', '/api/v1/printers/print/record', false],
    ['POST', '/api/v1/printers/Z1/ping', false],
    ['POST', '/api/v1/email-settings/test-send', false],
    ['POST', '/api/v1/data-import', false],
    // not the API at all
    ['POST', '/something/else', false],
    ['POST', '/media/upload', false],
  ])('%s %s -> %s', (method, path, expected) => {
    expect(isProtectedWrite(method, path)).toBe(expected)
  })
})

describe('isTransientResponse', () => {
  it.each([
    [408, {}, true],
    [429, {}, true],
    [502, {}, true],
    [503, {}, true],
    [504, {}, true],
    [409, { 'Idempotency-In-Progress': '1' }, true],
    // definitive answers
    [409, {}, false],
    [200, {}, false],
    [202, {}, false],
    [400, {}, false],
    [401, {}, false],
    [403, {}, false],
    [404, {}, false],
    [422, {}, false],
    [500, {}, false],
  ])('%s %j -> %s', (status, headers, expected) => {
    expect(isTransientResponse(new Response(null, { status, headers }))).toBe(expected)
  })
})
