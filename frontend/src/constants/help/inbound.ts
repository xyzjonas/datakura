import type { HelpFlow } from './types'

export const inboundFlow: HelpFlow = {
  id: 'inbound',
  label: 'Nákup (příjem zboží)',
  summary: 'Od objednávky u dodavatele (OV) po uložení zboží na skladová místa.',
  steps: [
    {
      id: 'create-ov',
      title: 'Vytvoření objednávky vydané (OV)',
      icon: 'sym_o_edit_note',
      description:
        'Skladník nebo nákupčí vytvoří OV pro dodavatele. Objednávka začíná ve stavu Koncept a lze ji libovolně upravovat.',
      sideEffects: ['Doklad dostane kód podle nastavené číselné řady (např. OV2026110003).'],
      settings: [
        {
          label: 'Číslování dokladů',
          description: 'Měsíční nebo roční číselná řada všech dokladů.',
          settingsTab: 'app',
        },
      ],
    },
    {
      id: 'items',
      title: 'Přidání položek',
      icon: 'sym_o_add_box',
      description:
        'Ke každé položce se zadá produkt, množství a nákupní cena. Podle produktu se vyžadují i další údaje, např. certifikace nebo požadavky na položku.',
      sideEffects: [
        'Při zadání nákupní ceny se nabídne navrhovaná prodejní cena = nákupní cena × koeficient prodejní ceny.',
      ],
      settings: [
        {
          label: 'Koeficient prodejní ceny',
          description:
            'Násobek nákupní ceny, ze kterého se navrhuje prodejní cena (hromadný přepočet je v Nastavení → Produkty).',
          settingsTab: 'app',
        },
        {
          label: 'Minimální hodnota položky',
          description: 'Položky s nižší hodnotou nelze do objednávky přidat.',
          settingsTab: 'app',
        },
        {
          label: 'Produkty a požadavky',
          description: 'Požadavky na položky a certifikace se nastavují u produktů.',
          settingsTab: 'products',
        },
      ],
    },
    {
      id: 'confirm',
      title: 'Potvrzení objednávky',
      icon: 'sym_o_check_circle',
      description:
        'Objednávka musí mít alespoň jednu položku (a certifikaci tam, kde je vyžadována). Po potvrzení přejde do stavu Objednáno.',
      sideEffects: [
        'Změna stavu OV: Koncept → Objednáno.',
        'Otevře se dialog s předvyplněným e-mailem dodavateli (šablona „Potvrzení objednávky (OV)“) s PDF objednávky; před odesláním ho lze upravit.',
      ],
      settings: [
        {
          label: 'E-mailové šablony',
          description: 'Text a přílohy e-mailů odesílaných v jednotlivých krocích.',
          settingsTab: 'email-templates',
        },
        {
          label: 'Šablony dokumentů',
          description: 'Vzhled tištěné / e-mailované objednávky.',
          settingsTab: 'documents',
        },
        {
          label: 'Nastavení e-mailu',
          description: 'Odesílatel a připojení SMTP.',
          settingsTab: 'email',
        },
      ],
    },
    {
      id: 'create-p',
      title: 'Vytvoření příjemky (P)',
      icon: 'sym_o_inventory',
      description:
        'Ke schválené OV se přiloží faktura dodavatele a vytvoří se příjemka. OV přejde do stavu Příjem, příjemka čeká na dopravě.',
      sideEffects: [
        'Změna stavu OV: Objednáno → Příjem; příjemka ve stavu Na cestě.',
        'Příjemka se automaticky vytiskne na výchozí tiskárně dokumentů, je-li zapnut automatický tisk.',
      ],
      settings: [
        {
          label: 'Automatický tisk příjemky',
          description: 'Po vytvoření příjemky ji vytisknout na výchozí tiskárně.',
          settingsTab: 'app',
        },
        {
          label: 'Tiskárny',
          description: 'Výchozí tiskárny dokumentů a štítků.',
          settingsTab: 'printers',
        },
      ],
    },
    {
      id: 'arrival',
      title: 'Příjezd a kontrola zboží',
      icon: 'sym_o_local_shipping',
      description:
        'Pracovník potvrdí příjezd zboží a vybere příjmové místo. Poškozené nebo chybějící zboží se přesune do dobropisu dodavateli. Část zboží lze odštěpit do podpříjemky a zpracovat rychleji.',
      sideEffects: [
        'Příjemka: Na cestě → Koncept.',
        'Vzniká dobropis dodavateli (čeká na potvrzení).',
      ],
    },
    {
      id: 'tracking',
      title: 'Evidence zboží: sériová čísla, balení, šarže',
      icon: 'sym_o_qr_code',
      description:
        'U každé řádky se určí, jak se zboží eviduje. Zaměnitelné (fungible) zboží se vede jako množství – kusy téhož produktu, balení a šarže jsou zaměnitelné. Nezaměnitelné zboží se eviduje po jednotlivých kusech (sériové číslo, jednotlivé balení nebo šarže) a každý kus má vlastní štítek.',
      settings: [
        {
          label: 'Balení',
          description: 'Typy balení použitelné při evidenci.',
          settingsTab: 'packaging',
        },
      ],
    },
    {
      id: 'confirm-p',
      title: 'Potvrzení příjemky a štítky',
      icon: 'sym_o_label',
      description:
        'Potvrzením vzniknou skladové položky, zapíší se pohyby a vytisknou se štítky. Příjemka přejde do stavu Čeká, OV do stavu Naskladnění.',
      sideEffects: [
        'Tisk interních štítků příjemky (šablona štítku přiřazená kroku „Příjemka“, jinak výchozí vzhled).',
        'Změna stavu: příjemka Koncept → Čeká, OV Příjem → Naskladnění.',
      ],
      settings: [
        {
          label: 'Šablony štítků',
          description: 'Vzhled štítků zboží.',
          settingsTab: 'labels',
        },
        {
          label: 'Tiskárny',
          description: 'Tiskárna štítků.',
          settingsTab: 'printers',
        },
      ],
    },
    {
      id: 'putaway',
      title: 'Naskladnění',
      icon: 'sym_o_move_item',
      description:
        'Pracovník přesouvá zboží z příjmového místa na cílová skladová místa. Jakmile na příjmovém místě nic nezbývá, příjemka i OV se automaticky dokončí.',
      sideEffects: [
        'Stav příjemky: Čeká → Probíhá → Dokončeno; OV se dokončí po dokončení všech příjemek.',
      ],
      settings: [
        {
          label: 'Skladová místa',
          description: 'Správa skladů a pozic.',
          settingsTab: 'location',
        },
      ],
    },
  ],
}
