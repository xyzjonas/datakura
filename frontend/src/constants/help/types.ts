import type { SettingsTab } from '@/constants/settings-tabs'

export interface HelpSetting {
  label: string
  description: string
  /** Settings tab where the option lives; omitted for options configured elsewhere. */
  settingsTab?: SettingsTab
}

export interface HelpStep {
  id: string
  title: string
  description: string
  icon: string
  /** Automatic side effects: emails, documents, labels, price recalculation, state changes. */
  sideEffects?: string[]
  /** Customisable options of this step. */
  settings?: HelpSetting[]
}

export interface HelpFlow {
  id: 'inbound' | 'outbound' | 'manufacturing'
  label: string
  summary: string
  steps: HelpStep[]
}
