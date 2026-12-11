export type InspectionCell = number | string | null
export type InspectionTable = { columns: string[]; rows: InspectionCell[][] }

export const isCellFilled = (cell: InspectionCell) => cell !== null && cell !== ''

/** Empty inputs come as '' - the API expects null for an empty cell. */
export const normalizeTable = (table: InspectionTable): InspectionTable => ({
  columns: table.columns,
  rows: table.rows.map((row) => row.map((cell) => (isCellFilled(cell) ? cell : null))),
})
