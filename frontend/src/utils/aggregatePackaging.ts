import type { WarehouseItemSchema } from '@/client'
import { round } from './round'

export interface WarehouseItemSchemaWithCount extends WarehouseItemSchema {
  itemsCount: number
}

export const aggregatePackaging = (locationItems: WarehouseItemSchema[]) => {
  return Object.values(
    locationItems.reduce(
      (acc, item) => {
        const key = `${item.product.code}_${item.unit_of_measure}_${item.package?.type ?? '---'}_${item.batch?.id ?? '---'}`

        if (!acc[key]) {
          acc[key] = {
            ...item,
            itemsCount: 1,
          }
        } else {
          acc[key].itemsCount += 1
          acc[key].amount = round(acc[key].amount + item.amount)
          acc[key].reserved_amount = round(
            (acc[key].reserved_amount ?? 0) + (item.reserved_amount ?? 0),
          )
          acc[key].free_amount = round((acc[key].free_amount ?? 0) + (item.free_amount ?? 0))
        }

        return acc
      },
      {} as Record<string, WarehouseItemSchemaWithCount>,
    ),
  )
}
