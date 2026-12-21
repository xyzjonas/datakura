import type { HelpFlow } from './types'

export const manufacturingFlow: HelpFlow = {
  id: 'manufacturing',
  label: 'Výroba',
  summary:
    'Výrobní požadavek: výdej materiálu, výroba (interní i externí) a příjem hotových výrobků.',
  steps: [
    {
      id: 'create',
      title: 'Vytvoření výrobního požadavku',
      icon: 'sym_o_factory',
      description:
        'Požadavek je buď interní (vyrábíme sami), nebo externí (vyrábí dodavatel). Každá řádka určuje vstupní materiál (výdej) a výrobek (příjem).',
    },
    {
      id: 'items',
      title: 'Vstupy a výstupy',
      icon: 'sym_o_swap_horiz',
      description:
        'Vstupní materiál se vydává ze skladu výdejkou (ZV), hotové výrobky se přijímají příjemkou (ZP). Výdejky ZV se neplánují – respektují jen rezervace prodejních výdejek.',
      sideEffects: [
        'Vznikne výdejka ZV a příjemka ZP.',
        'Příjemka ZP se automaticky vytiskne, je-li zapnut automatický tisk.',
      ],
      settings: [
        {
          label: 'Automatický tisk příjemky',
          description: 'Platí i pro příjemky z výroby.',
          settingsTab: 'app',
        },
        {
          label: 'Šablony štítků',
          description: 'Interní štítek příjemky z výrobního požadavku.',
          settingsTab: 'labels',
        },
      ],
    },
    {
      id: 'price',
      title: 'Cena výrobku a přirážka dodavatele',
      icon: 'sym_o_payments',
      description:
        'Standardně je příjem hodnotově neutrální: jednotková cena výrobku = zmrazená cena vstupů / vyrobené množství. Cenu výrobku lze přepsat (0 je platná hodnota) – pak se u řádky ukáže zisk. U externí výroby se k řádce zadává přirážka dodavatele (celková částka za řádku v CZK): jednotková cena = (cena vstupů + přirážka) / vyrobené množství. Dokud nejsou všechny řádky oceněny, nelze příjemku potvrdit.',
      sideEffects: [
        'Celková cena požadavku = hodnota příjmu − hodnota výdeje (k porovnání s fakturou dodavatele).',
      ],
    },
    {
      id: 'measurements',
      title: 'Měření a dokument',
      icon: 'sym_o_straighten',
      description:
        'K výrobkům se zapisují naměřené hodnoty do tabulky měření. Z nich vzniká rozměrový protokol a prohlášení o shodě.',
      sideEffects: ['Tisk rozměrového protokolu (CS / EN) a prohlášení o shodě.'],
      settings: [
        {
          label: 'Šablony dokumentů',
          description: 'Vzhled protokolů a prohlášení o shodě.',
          settingsTab: 'documents',
        },
      ],
    },
    {
      id: 'receipt',
      title: 'Příjem hotových výrobků',
      icon: 'sym_o_inventory',
      description:
        'Příjemka ZP se zpracuje stejně jako běžná příjemka: potvrzení, štítky a uskladnění.',
      sideEffects: ['Tisk štítků výrobků.'],
    },
  ],
}
