import type { CreditNoteBaseSchema } from '@/client'

export const CREDIT_NOTE_STATE_OPTIONS: { label: string; value: CreditNoteBaseSchema['state'] }[] =
  [
    { label: 'Čeká na potvrzení', value: 'waiting_for_confirmation' },
    { label: 'Potvrzeno', value: 'confirmed' },
    { label: 'Zamítnuto', value: 'rejected' },
  ]

/** Notes of both directions are told apart in the UI by these labels. */
export const CREDIT_NOTE_DIRECTION_LABELS = {
  issued: { title: 'Vydané dobropisy', party: 'Odběratel', document: 'DOBROPIS' },
  received: { title: 'Přijaté dobropisy', party: 'Dodavatel', document: 'PŘIJATÝ DOBROPIS' },
} as const
