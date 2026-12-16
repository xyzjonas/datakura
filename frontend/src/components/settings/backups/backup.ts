import type { ProductBackupFrequency, ProductBackupScheduleUpdateSchema } from '@/client'

type Option<T> = { label: string; value: T }

export const FREQUENCY_OPTIONS: Option<ProductBackupFrequency>[] = [
  { label: 'Denně', value: 'daily' },
  { label: 'Týdně', value: 'weekly' },
  { label: 'Měsíčně', value: 'monthly' },
]

// the values follow the crontab convention of the backend (0 = Sunday)
export const WEEKDAY_OPTIONS: Option<number>[] = [
  { label: 'Pondělí', value: 1 },
  { label: 'Úterý', value: 2 },
  { label: 'Středa', value: 3 },
  { label: 'Čtvrtek', value: 4 },
  { label: 'Pátek', value: 5 },
  { label: 'Sobota', value: 6 },
  { label: 'Neděle', value: 0 },
]

export const DAYS_OF_MONTH = Array.from({ length: 28 }, (_, i) => i + 1)

export const formatTime = (hour: number, minute: number): string =>
  `${String(hour).padStart(2, '0')}:${String(minute).padStart(2, '0')}`

export const parseTime = (value: string | null): { hour: number; minute: number } | null => {
  const match = /^(\d{1,2}):(\d{2})$/.exec(value ?? '')
  if (!match) {
    return null
  }
  const hour = Number(match[1])
  const minute = Number(match[2])
  return hour > 23 || minute > 59 ? null : { hour, minute }
}

/** Human readable (Czech) cadence, e.g. "Týdně: Pondělí v 02:00" */
export const describeSchedule = (schedule: ProductBackupScheduleUpdateSchema): string => {
  const time = formatTime(schedule.hour ?? 2, schedule.minute ?? 0)
  if (schedule.frequency === 'weekly') {
    const weekday = WEEKDAY_OPTIONS.find((o) => o.value === schedule.weekday)?.label ?? '?'
    return `Týdně: ${weekday} v ${time}`
  }
  if (schedule.frequency === 'monthly') {
    return `Měsíčně: ${schedule.day_of_month ?? '?'}. den v ${time}`
  }
  return `Denně v ${time}`
}

/** Switching the frequency fills in the day the new frequency needs, drops the other one */
export const withFrequency = (
  schedule: ProductBackupScheduleUpdateSchema,
  frequency: ProductBackupFrequency,
): ProductBackupScheduleUpdateSchema => ({
  ...schedule,
  frequency,
  weekday: frequency === 'weekly' ? (schedule.weekday ?? 1) : null,
  day_of_month: frequency === 'monthly' ? (schedule.day_of_month ?? 1) : null,
})

export const formatSize = (bytes: number): string => {
  if (bytes < 1024) {
    return `${bytes} B`
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} kB`
  }
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export const TRIGGER_LABELS: Record<string, string> = {
  manual: 'Ruční',
  scheduled: 'Plánovaná',
  pre_restore: 'Před obnovou',
}

export const STATUS_LABELS: Record<string, string> = {
  running: 'Probíhá',
  succeeded: 'Hotovo',
  failed: 'Selhala',
}

/** Stages reported by the backup tasks (`BackupJobStatusSchema.stage`) */
export const STAGE_LABELS: Record<string, string> = {
  backup: 'Zálohuji',
  pre_restore_backup: 'Záloha před obnovou',
  restore: 'Obnovuji',
  products: 'Import produktů',
}

/** What the generic backups table needs of a backup (products and settings alike) */
export interface BackupRow {
  id: number
  filename: string
  size: number
  trigger: string
  status: string
  error: string
  created: string
  job_id: string
  count?: number
}
