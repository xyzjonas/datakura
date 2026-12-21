import type { HelpFlow } from './types'

export const outboundFlow: HelpFlow = {
  id: 'outbound',
  label: 'Prodej (výdej zboží)',
  summary: 'Od nabídky a objednávky přijaté (OP) po vychystání, doručení a fakturaci.',
  steps: [
    {
      id: 'offer',
      title: 'Nabídka (volitelné)',
      icon: 'sym_o_request_quote',
      description:
        'Obchodník může nejdřív připravit nabídku (kalkulaci) a libovolně ji upravovat. Z nabídky se pak vytvoří objednávka.',
      sideEffects: ['E-mail s nabídkou zákazníkovi (šablona „Nabídka“) s PDF přílohou.'],
      settings: [
        {
          label: 'E-mailové šablony',
          description: 'Předmět a text e-mailu s nabídkou.',
          settingsTab: 'email-templates',
        },
        {
          label: 'Šablony dokumentů',
          description: 'Vzhled PDF nabídky.',
          settingsTab: 'documents',
        },
      ],
    },
    {
      id: 'create-op',
      title: 'Vytvoření objednávky přijaté (OP)',
      icon: 'sym_o_shopping_cart',
      description:
        'Objednávka vzniká z nabídky nebo přímo. Ceny položek vycházejí z ceníku produktu, slev zákazníka a skupiny slev.',
      sideEffects: ['Stav OP: Potvrzeno.'],
      settings: [
        {
          label: 'Slevové skupiny',
          description: 'Slevy zákazníků.',
          settingsTab: 'discounts',
        },
        {
          label: 'Minimální zisk objednávky',
          description: 'Minimální marže / přirážka, pod kterou objednávku nelze potvrdit.',
          settingsTab: 'app',
        },
        {
          label: 'Výchozí doba doručení',
          description:
            'Počet pracovních dnů pro výpočet plánovaného data expedice (lze přepsat u způsobu dopravy).',
          settingsTab: 'app',
        },
        {
          label: 'Způsoby dopravy',
          description: 'Doba doručení a další vlastnosti dopravy.',
          settingsTab: 'shipping',
        },
      ],
    },
    {
      id: 'confirm-op',
      title: 'Potvrzení objednávky',
      icon: 'sym_o_check_circle',
      description:
        'Objednávka musí mít alespoň jednu položku (a země původu / zákaznické kódy produktů tam, kde jsou vyžadovány). Po potvrzení vzniká výdejka s plánem vychystání.',
      sideEffects: [
        'Stav OP: Potvrzeno → Kompletace; vznikne výdejka (V) pro fyzické položky.',
        'Plán vychystání: každá řádka se naplánuje na konkrétní skladovou položku (viz další krok).',
        'Automatický tisk výdejky.',
        'Otevře se dialog s e-mailem zákazníkovi (potvrzení objednávky) s PDF přílohou.',
      ],
      settings: [
        {
          label: 'E-mailové šablony',
          description: 'Potvrzení objednávky (OP).',
          settingsTab: 'email-templates',
        },
        {
          label: 'Šablony dokumentů',
          description: 'Vzhled objednávky a výdejky.',
          settingsTab: 'documents',
        },
      ],
    },
    {
      id: 'picking-plan',
      title: 'Itinerář vychystávání',
      icon: 'sym_o_route',
      description:
        'Systém navrhne, ze kterých skladových položek se bude vychystávat: nejdřív splňující požadavky (produkt, balení, šarže), pak zboží bez šarže, otevřená před zapečetěnými, menší zásoby dřív, nejstarší dřív (FIFO) a nakonec podle kódu skladového místa. Rezervace blokuje jen ostatní výdejky. Nedostatek zboží objednávku neblokuje – chybějící množství je označeno červeně.',
      sideEffects: ['Rezervace skladových položek (lze přeplánovat tlačítkem „Přeoptimalizovat“).'],
    },
    {
      id: 'pick',
      title: 'Vychystávání',
      icon: 'sym_o_barcode_scanner',
      description:
        'Pracovník skenuje čárové kódy navržených (nebo zaměnitelných) položek. Lze vychystat i méně než požadované množství, zbytek zůstane otevřený. Vychystání lze vrátit zpět, dokud výdejka není dokončena.',
      sideEffects: [
        'Stav výdejky: Čeká → Probíhá → Dokončeno, odvozeno z vychystaných řádků.',
        'Expediční štítky (podle šablony štítku kroku „Výdejka“).',
        'Po dokončení všech výdejek přejde OP do stavu Odesláno.',
      ],
      settings: [
        {
          label: 'Šablony štítků',
          description: 'Expediční štítek výdejky.',
          settingsTab: 'labels',
        },
        {
          label: 'Tiskárny',
          description: 'Tiskárna štítků a dokumentů.',
          settingsTab: 'printers',
        },
      ],
    },
    {
      id: 'delivery',
      title: 'Dodací list a odeslání',
      icon: 'sym_o_local_shipping',
      description:
        'K vychystané objednávce se vytiskne dodací list a pošle se e-mailem zákazníkovi.',
      sideEffects: ['E-mail s dodacím listem (šablona „Dodací list“).', 'Tisk dodacího listu.'],
      settings: [
        {
          label: 'E-mailové šablony',
          description: 'Šablona e-mailu s dodacím listem.',
          settingsTab: 'email-templates',
        },
      ],
    },
    {
      id: 'quick-sell',
      title: 'Odchylka: rychlý prodej',
      icon: 'sym_o_bolt',
      description:
        'Zákazník si zboží bere hned. Objednávka se vytvoří, potvrdí a otevře se prázdná výdejka v jednom kroku. Položky se přidávají skenem a vychystávají se okamžitě. Nelze přidat zboží, které není volně skladem. Výdejka se nedokončí vychystáním, ale tlačítkem „Uzavřít“. Nevytváří se potvrzení objednávky ani se netiskne výdejka.',
      sideEffects: ['Stav OP po uzavření: Odesláno; dál běží běžná fakturace.'],
    },
    {
      id: 'invoice',
      title: 'Fakturace a platba',
      icon: 'sym_o_receipt_long',
      description:
        'Účetní vyfakturuje jednu nebo více objednávek s dokončenou výdejkou. Zaplacení se označuje ručně.',
      sideEffects: [
        'Stav OP: Odesláno → Vyfakturováno (nebo Čeká na úhradu po splatnosti) → Uhrazeno.',
        'E-mail s fakturou (šablona „Faktura“).',
      ],
      settings: [
        {
          label: 'Platební metody',
          description: 'Způsoby platby a splatnost.',
          settingsTab: 'payments',
        },
        {
          label: 'E-mailové šablony',
          description: 'Šablona e-mailu s fakturou.',
          settingsTab: 'email-templates',
        },
      ],
    },
  ],
}
