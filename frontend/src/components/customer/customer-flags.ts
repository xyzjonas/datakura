import type { CustomerFlagsPatchSchema } from '@/client'

export type CustomerFlagKey = keyof CustomerFlagsPatchSchema

export interface CustomerFlagDefinition {
  key: CustomerFlagKey
  label: string
  description: string
  /** e2e/test selector kept from the original dialog */
  dataTest?: string
}

export const CUSTOMER_FLAGS: CustomerFlagDefinition[] = [
  {
    key: 'is_self',
    label: 'Naše firma',
    description:
      'Zákazník představuje naši vlastní firmu. Použije se jako dodavatel na vystavených fakturách. Může existovat pouze jedna.',
  },
  {
    key: 'is_supplier',
    label: 'Dodavatel',
    description:
      'Hlavní role zákazníka je dodavatel (vydané objednávky). Pokud je vypnuto, jde o odběratele s přijatými objednávkami. Určuje pouze, co se zobrazuje v detailu zákazníka.',
  },
  {
    key: 'requires_origin_country',
    label: 'Vyžaduje zemi původu zboží',
    description:
      'Každá položka objednávky tohoto zákazníka musí mít požadovanou zemi původu, jinak nelze objednávku předat do skladu. Země se pak uvádí na faktuře.',
    dataTest: 'requires-origin-country',
  },
  {
    key: 'requires_own_codes',
    label: 'Objednává podle vlastních kódů',
    description:
      'Každá položka objednávky tohoto zákazníka musí mít jeho vlastní kód produktu, jinak nelze objednávku potvrdit. Na dokladech se pak uvádí pouze tyto kódy.',
    dataTest: 'requires-own-codes',
  },
  {
    key: 'requires_order_email',
    label: 'Zasílat potvrzení objednávky e-mailem',
    description:
      'Při finálním potvrzení vydané objednávky (OV) tomuto dodavateli se nabídne odeslání objednávky e-mailem. Navíc musí být zapnuté v Nastavení › E-mailové šablony (ve výchozím stavu vypnuto).',
    dataTest: 'requires-order-email',
  },
  {
    key: 'minimum_item_value_enabled',
    label: 'Zaokrouhlovat na minimální hodnotu položky',
    description:
      'Položky s nižší celkovou cenou se zaokrouhlí nahoru na minimální hodnotu (vlastní, nebo globální). Po vypnutí se minimum pro tohoto zákazníka vůbec neuplatní.',
  },
  {
    key: 'data_collection_agreement',
    label: 'GDPR - souhlas se sběrem dat',
    description: 'Zákazník udělil souhlas se shromažďováním a zpracováním svých osobních údajů.',
  },
  {
    key: 'marketing_data_use_agreement',
    label: 'Marketing - souhlas s použitím dat',
    description: 'Zákazník souhlasí s použitím svých údajů pro marketingové účely a nabídky.',
  },
  {
    key: 'is_valid',
    label: 'Platný',
    description:
      'Zákazník je aktivní a lze jej vybírat v nových objednávkách. Vypněte u zákazníků, se kterými již nespolupracujeme.',
  },
  {
    key: 'is_deleted',
    label: 'Smazaný',
    description:
      'Zákazník je označen jako smazaný a skrytý ze seznamů. Historie objednávek a faktur zůstává zachována.',
  },
]

export const customerTypeLabel = (type: string | null | undefined): string =>
  ({ FIRMA: 'Firma', OSOBA: 'Osoba' })[type ?? ''] ?? type ?? ''
