import { beforeEach, describe, expect, it, vi } from 'vitest'

const native = vi.hoisted(() => ({ value: false }))
vi.mock('@capacitor/core', () => ({ Capacitor: { isNativePlatform: () => native.value } }))

import {
  API_BASE_URL_STORAGE_KEY,
  getApiBaseUrl,
  normalizeBaseUrl,
  resolveUrl,
  setApiBaseUrl,
} from '../api-base-url'

describe('normalizeBaseUrl', () => {
  it.each([
    ['http://10.0.0.35:8080', 'http://10.0.0.35:8080'],
    ['http://10.0.0.35:8080/', 'http://10.0.0.35:8080'],
    ['  10.0.0.35:8080  ', 'http://10.0.0.35:8080'],
    ['https://erp.example.com/some/path/', 'https://erp.example.com'],
    ['HTTP://Example.com', 'http://example.com'],
    ['localhost:8000', 'http://localhost:8000'],
  ])('%j -> %s', (input, expected) => {
    expect(normalizeBaseUrl(input)).toBe(expected)
  })

  it.each([[''], ['   '], [null], [undefined], ['ftp://server'], ['http://'], ['://nonsense']])(
    '%j is invalid',
    (input) => {
      expect(normalizeBaseUrl(input)).toBeNull()
    },
  )
})

describe('getApiBaseUrl / resolveUrl', () => {
  beforeEach(() => {
    localStorage.clear()
    native.value = false
    vi.unstubAllEnvs()
  })

  it('is empty on the web even when a URL is stored', () => {
    setApiBaseUrl('http://10.0.0.35:8080')
    expect(getApiBaseUrl()).toBe('')
    expect(resolveUrl('/media/a.pdf')).toBe('/media/a.pdf')
  })

  it('prefers the stored URL over the build-time default natively', () => {
    native.value = true
    vi.stubEnv('VITE_API_BASE_URL', 'http://build.default:8081')
    expect(getApiBaseUrl()).toBe('http://build.default:8081')
    setApiBaseUrl('http://10.0.0.35:8080')
    expect(getApiBaseUrl()).toBe('http://10.0.0.35:8080')
  })

  it('ignores a garbage stored value and falls back natively', () => {
    native.value = true
    localStorage.setItem(API_BASE_URL_STORAGE_KEY, 'ftp://nope')
    expect(getApiBaseUrl()).toBe('')
  })

  it.each([
    ['/media/a.pdf', 'http://10.0.0.35:8080/media/a.pdf'],
    ['/media/logo/new.png?x=1', 'http://10.0.0.35:8080/media/logo/new.png?x=1'],
    ['https://cdn.example.com/a.png', 'https://cdn.example.com/a.png'],
    ['//cdn.example.com/a.png', '//cdn.example.com/a.png'],
    ['blob:abc', 'blob:abc'],
    ['', ''],
    [null, null],
    [undefined, undefined],
  ])('natively resolves %j -> %j', (input, expected) => {
    native.value = true
    setApiBaseUrl('http://10.0.0.35:8080')
    expect(resolveUrl(input)).toBe(expected)
  })
})
