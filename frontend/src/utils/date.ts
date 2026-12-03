export const formatDateLong = (date?: string | Date | null) => {
  if (!date) {
    return '-'
  }
  return new Date(date).toLocaleDateString(undefined, {
    day: '2-digit',
    month: 'long',
    weekday: 'short',
  })
}

export const formatDateTimeLong = (date: string | Date) => {
  const acutalDate = new Date(date)
  return `${formatDateLong(date)} - ${acutalDate.toLocaleTimeString()}`
}

export const formatDateShort = (value: string) =>
  new Date(value).toLocaleDateString('cs-CZ', {
    month: 'long',
    day: 'numeric',
  })

export const formatDateWithYear = (value?: string | Date | null) =>
  value
    ? new Date(value).toLocaleDateString('cs-CZ', {
        day: 'numeric',
        month: 'numeric',
        year: 'numeric',
      })
    : '-'

const pad2 = (n: number) => `${n}`.padStart(2, '0')

/** Local calendar date as `YYYY-MM-DD` (no UTC shift, unlike `toISOString`). */
export const toIsoDate = (date: Date) =>
  `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`

/** First and last day of the month containing `now`, as `YYYY-MM-DD`. */
export const currentMonthRange = (now: Date = new Date()) => ({
  from: toIsoDate(new Date(now.getFullYear(), now.getMonth(), 1)),
  to: toIsoDate(new Date(now.getFullYear(), now.getMonth() + 1, 0)),
})
