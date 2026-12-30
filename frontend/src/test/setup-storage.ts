/**
 * Node >= 25 ships an experimental global `localStorage` getter that yields `undefined`
 * unless `--localstorage-file` is passed. It shadows the jsdom implementation inside Vitest,
 * so `localStorage.clear()` and friends blow up. Install a deterministic in-memory Storage instead.
 */
class MemoryStorage implements Storage {
  private data = new Map<string, string>()

  get length(): number {
    return this.data.size
  }

  clear(): void {
    this.data.clear()
  }

  getItem(key: string): string | null {
    return this.data.get(String(key)) ?? null
  }

  key(index: number): string | null {
    return [...this.data.keys()][index] ?? null
  }

  removeItem(key: string): void {
    this.data.delete(String(key))
  }

  setItem(key: string, value: string): void {
    this.data.set(String(key), String(value))
  }

  [name: string]: unknown
}

for (const name of ['localStorage', 'sessionStorage'] as const) {
  const storage = new MemoryStorage()
  for (const target of new Set([globalThis, globalThis.window ?? globalThis])) {
    Object.defineProperty(target, name, { value: storage, configurable: true, writable: true })
  }
}

// tests run as an admin by default (cost data visible); specs mock `isAdmin` for non-admins
globalThis.localStorage.setItem('session-user', JSON.stringify({ group: 'admin' }))
