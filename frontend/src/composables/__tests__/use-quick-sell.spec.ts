import { beforeEach, describe, expect, it, vi } from 'vitest'
import { quickSellErrorMessage, useQuickSell } from '../use-quick-sell'

const { create, close, addAndPick, push } = vi.hoisted(() => ({
  create: vi.fn(),
  close: vi.fn(),
  addAndPick: vi.fn(),
  push: vi.fn(),
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesOutboundOrdersCreateQuickOrder: create,
  warehouseApiRoutesOutboundOrdersCloseQuickOrder: close,
  warehouseApiRoutesWarehouseAddAndPickQuickSellItem: addAndPick,
}))
vi.mock('vue-router', () => ({ useRouter: () => ({ push }) }))

const failure = (code: string, exception: string) => ({
  data: undefined,
  error: { error: { error_code: code, message: 'x', exception } },
})

beforeEach(() => vi.clearAllMocks())

describe('quickSellErrorMessage', () => {
  it.each([
    [failure('WAR_0012', 'Nedostatek volného zboží'), 'Nedostatek volného zboží'],
    [failure('WAR_0001', 'English'), 'Operaci rychlého prodeje se nepodařilo dokončit.'],
    [{ error: 'boom' }, 'Operaci rychlého prodeje se nepodařilo dokončit.'],
  ])('%j -> %s', (response, message) => {
    expect(quickSellErrorMessage(response)).toBe(message)
  })
})

describe('useQuickSell', () => {
  it('start creates the sale and jumps to its výdejka', async () => {
    create.mockResolvedValue({ data: { data: { order_code: 'OP1', warehouse_order_code: 'V1' } } })
    const { start, error } = useQuickSell()

    expect(await start('ASF')).toBe(true)

    expect(create).toHaveBeenCalledWith({ body: { customer_code: 'ASF' } })
    expect(push).toHaveBeenCalledWith({
      name: 'warehouseOutboundOrderDetail',
      params: { code: 'V1' },
    })
    expect(error.value).toBeNull()
  })

  it('start failure stays inline and does not navigate', async () => {
    create.mockResolvedValue(failure('WAR_0012', 'Nelze'))
    const { start, error } = useQuickSell()

    expect(await start('ASF')).toBe(false)

    expect(push).not.toHaveBeenCalled()
    expect(error.value).toBe('Nelze')
  })

  it('network failure gets the fallback message', async () => {
    create.mockRejectedValue(new Error('offline'))
    const { start, error } = useQuickSell()

    await start('ASF')

    expect(error.value).toBe('Operaci rychlého prodeje se nepodařilo dokončit.')
  })

  it('close reports the outcome and clears an old error on retry', async () => {
    close.mockResolvedValueOnce(failure('WAR_0012', 'Nejsou vyskladněné')).mockResolvedValueOnce({
      data: { data: {} },
    })
    const { close: closeSale, error } = useQuickSell()

    expect(await closeSale('OP1')).toBe(false)
    expect(error.value).toBe('Nejsou vyskladněné')
    expect(await closeSale('OP1')).toBe(true)
    expect(error.value).toBeNull()
    expect(close).toHaveBeenCalledWith({ path: { order_code: 'OP1' } })
  })

  it('addAndPick returns the updated výdejka or the inline error', async () => {
    addAndPick
      .mockResolvedValueOnce({ data: { data: { code: 'V1' } } })
      .mockResolvedValueOnce(failure('WAR_0012', 'Málo zboží'))
    const { addAndPick: add, error } = useQuickSell()

    expect(await add('V1', 5, 2)).toEqual({ code: 'V1' })
    expect(addAndPick).toHaveBeenCalledWith({
      path: { code: 'V1' },
      body: { warehouse_item_id: 5, amount: 2 },
    })
    expect(await add('V1', 5, 99)).toBeUndefined()
    expect(error.value).toBe('Málo zboží')
  })
})
