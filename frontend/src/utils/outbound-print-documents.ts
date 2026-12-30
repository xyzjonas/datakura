import type { DocumentTarget } from '@/client'

/** Documents printable from a customer order (OP); the conformity declarations cover all its issue notes */
export const OUTBOUND_ORDER_PRINT_DOCUMENTS: { target: DocumentTarget; label: string }[] = [
  { target: 'outbound_order', label: 'Objednávka' },
  { target: 'conformity_declaration_cs', label: 'Prohlášení o shodě (CS)' },
  { target: 'conformity_declaration_en', label: 'Prohlášení o shodě (EN)' },
]

/** Documents printable from a calculation (nabídka) */
export const OUTBOUND_CALCULATION_PRINT_DOCUMENTS: { target: DocumentTarget; label: string }[] = [
  { target: 'offer', label: 'Nabídka' },
]
