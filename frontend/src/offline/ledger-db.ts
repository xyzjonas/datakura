import type { LedgerEntry } from './types'

const DB_NAME = 'datakura-write-ledger'
const STORE = 'entries'

let dbPromise: Promise<IDBDatabase> | undefined

function open(): Promise<IDBDatabase> {
  if (dbPromise) return dbPromise
  const promise = new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, 1)
    request.onupgradeneeded = () => {
      const store = request.result.createObjectStore(STORE, { keyPath: 'id' })
      store.createIndex('status', 'status')
    }
    request.onsuccess = () => {
      const db = request.result
      // a newer SW / tab wants to upgrade or the browser evicts us: reconnect next time
      db.onclose = db.onversionchange = () => {
        dbPromise = undefined
        db.close()
      }
      resolve(db)
    }
    request.onerror = () => reject(request.error)
  }).catch((error) => {
    dbPromise = undefined // don't cache a failure - storage may come back
    throw error
  })
  dbPromise = promise
  return promise
}

function wrap<T>(request: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })
}

async function store(mode: IDBTransactionMode): Promise<IDBObjectStore> {
  const db = await open()
  return db.transaction(STORE, mode).objectStore(STORE)
}

export async function dbPut(entry: LedgerEntry): Promise<void> {
  await wrap((await store('readwrite')).put(entry))
}

export async function dbGet(id: string): Promise<LedgerEntry | undefined> {
  return wrap((await store('readonly')).get(id))
}

export async function dbGetAll(): Promise<LedgerEntry[]> {
  return wrap((await store('readonly')).getAll())
}

export async function dbDelete(id: string): Promise<void> {
  await wrap((await store('readwrite')).delete(id))
}

/** Test helper - drops the cached connection and the database */
export async function dbReset(): Promise<void> {
  if (dbPromise) {
    ;(await dbPromise.catch(() => undefined))?.close()
    dbPromise = undefined
  }
  await new Promise<void>((resolve) => {
    const request = indexedDB.deleteDatabase(DB_NAME)
    request.onsuccess = request.onerror = request.onblocked = () => resolve()
  })
}
