import { useLocalStorage } from '@vueuse/core'
import { computed } from 'vue'

export type ChangelogEntry = {
  version: string
  releaseDate?: string
  rows: string[]
}

export const APP_VERSION = '0.1.5'
export const STORAGE_KEY = 'app-last-acknowledged-version'

export const CHANGELOG_ENTRIES: ChangelogEntry[] = [
  {
    version: '0.1.5',
    releaseDate: '2026-12-30',
    rows: [
      'update balíčku weasyprint -> v0.70',
    ],
  },
  {
    version: '0.1.4',
    releaseDate: '2026-12-30',
    rows: [
      'Nabídka tisku/PDF v detailu nabídky',
      'Ruční odeslání e-mailu s dodacím listem pro jakýkoli typ dopravy',
      'Sjednocení šablon dodacího listu a výdejky',
      'Sloupec s hmotností položky u odchozích dokladů',
      'Skrytí nákupních cen, marží a slev před uživateli bez role administrátora',
      'Dodací adresa a kontakt v patičce dodacího listu',
      'Zřetelná indikace stavu při mazání hesla SMTP',
      'Tisk nefyzických řádků objednávky na dodacím listu',
      'Seznam výdejek: přepínač zobrazení dokončených, sloupec s datem dokončení',
      'Skupina zákazníků je nově nepovinná',
      'Role: nabídky, fakturace a dobropisy jen pro administrátory',
      'Štítek skladové dostupnosti u řádků položek vydané objednávky',
      'Zelený indikátor uložené ceny zákazníka',
      'Souhrn celkové hmotnosti objednávky na tiscích s cenami',
      'Zobrazení dalších umístění položky při skladovém přesunu',
      'Stránka se seznamem skladových pohybů',
      'Nastavitelná priorita skladů pro návrhy vychystávání',
      'Formulář zákazníka: předvyplnění z ARES podle IČO',
      'Nové pořadí sloupců v seznamu přijatých objednávek, přidáno datum dodání',
      'Nové pořadí sloupců u vydaných objednávek, přidáno číslo faktury dodavatele a datum dodání',
      'Kaskádové mazání prázdných umístění spolu se skladem',
      'Rychlý prodej: typ osobní odběr + automatický dodací list',
      'Stránka nápovědy s časovými osami procesů',
    ],
  },
  {
    version: '0.1.3',
    releaseDate: '2026-12-21',
    rows: [
      'Popisky žadatele/pracoviště u výrobní zakázky',
      'Cenová přirážka dodavatele u položek externí objednávky',
      'Vrácení potvrzovacího kroku, DUZP lze upravit a je předvyplněné',
    ],
  },
  {
    version: '0.1.2',
    releaseDate: '2026-12-20',
    rows: [
      'Možnost opravy stavu skladu přepočtem nákupních cen skladových položek.',
      'Možnost promazání skladu',
    ],
  },
  {
    version: '0.1.1',
    releaseDate: '2026-12-20',
    rows: ['Oprava: podepisování APK pomocí stabilního release keystore'],
  },
  {
    version: '0.1.0',
    releaseDate: '2026-12-18',
    rows: [
      'Oprava buňky objednávky',
      'Prohlášení o shodě tisknutelné ze zákaznické objednávky',
      'Sloupec certifikace v šabloně příjemky',
      'Vyhledávání odchozích objednávek podle externího kódu',
      'Rychlý prodej zaměnitelného/šaržového zboží s vyhledáváním produktů',
    ],
  },
  {
    version: '0.0.11',
    releaseDate: '2026-12-17',
    rows: [
      'Vychystávání: možnost vrátit zpět vychystanou položku a znovu vychystat vrácenou položku',
      'Vychystávání: přijetí zaměnitelných položek u rezervovaných řádků a úprava množství i pod požadovanou hodnotu',
      'Vychystávání již nelze přetáhnout nad požadované množství; opraveno zasekávání výdejky',
      'Odchozí objednávku s vychystaným zbožím nelze zrušit',
      'Srozumitelné chybové hlášky přímo ve formuláři při neshodě vychystávané položky, požadavků na položku a při zakázaném rozbalení',
      'Příjemka: opraveno dělení řádku bez nulového zbytku a stav čekající položky podle umístění',
      'Výdejka: rozpojené řádky a tisk dodacího listu',
      'Rychlý prodej (rychlá objednávka) s předvyplněným datem dodání',
      'Plánované datum expedice na odchozí objednávce, zvýraznění po termínu',
      'Výchozí typ dopravy u zákazníka',
      'Nová úvodní stránka s přizpůsobitelným rozložením a widgetem odchozích objednávek (řazení, zvýraznění)',
      'Faktury: potvrzení odchozí faktury (DUZP se vyplní při potvrzení), označení odeslání e-mailem a hromadný export do ABRA',
      'Dobropis tiskne záporné částky a rekapitulaci DPH',
      'Více SMTP účtů a HTML šablony e-mailů s podpisem a logem',
      'Hromadný přepočet základní prodejní ceny produktů',
      'Kompletní export a import nastavení, konfigurovatelná záloha katalogu produktů',
      'Smazání poslední inventurní uzávěrky skladu',
      'Přepínač „Zobrazit vše“ u skladových a výrobních seznamů; na čtečce skryté dokončené výdejky a příjemky',
      'Výroba: přepsání jednotkové ceny výstupu a zobrazení zisku',
      'Tlačítko Zpět v Android aplikaci a kopírování do schránky v nezabezpečeném kontextu',
      'Import: ignorování nespolehlivé jednotky ceny a výchozí typ produktu Zboží',
    ],
  },
  {
    version: '0.0.10',
    releaseDate: '2026-12-15',
    rows: [
      'Štítek jako uspořádaný seznam sekcí se zarovnáním',
      'Možnosti záhlaví dokumentů: logo vlevo a ohraničení nadpisu',
      'Oprava přetékání a drobné úpravy',
      'Rozpoznávání aliasů lokací při vyhledávání podle čárového kódu a v dialogu pro vychystávání',
    ],
  },
  {
    version: '0.0.9',
    releaseDate: '2026-12-14',
    rows: [
      'Rekapitulace DPH v šablonách faktur',
      'Hlavička objednávky na faktuře tiskne externí kód faktury',
      'Šablony výrobních zakázek',
      'Android APK (Capacitor)',
    ],
  },
  {
    version: '0.0.8',
    releaseDate: '2026-12-11',
    rows: [
      'Šablona prohlášení o shodě',
      'Šablona rozměrové zprávy pro výrobní zakázky',
      'Tabulka kontroly kvality pro každou položku',
      'Propojení výrobní zakázky se zákaznickou objednávkou',
      'Export/import xlsx produktů',
      'Vylepšení řádku záhlaví objednávky, přidána možnost zarovnání a externí kód',
    ],
  },
  {
    version: '0.0.7',
    releaseDate: '2026-12-10',
    rows: [
      '( ! ) Chytrý itinerář vyskladění - optimalizace tras a pořadí vyskladnění',
      'Tlačítko „tisknout vše“ pro štítky na výdejce na čtečce',
      'Rozpoznávání kódů umístění s prefixem skladu, např.: C-AA-01-01',
      'Skrytí hlavičky nákupní ceny v inkognito režimu',
      'Dvousloupcové sekce štítků + atributy externího kódu / certifikace',
      'Sjednocení příloh objednávek',
      'Upozornění na duplicitní externí kódy objednávek',
      'Potvrzení příjezdu příjemky ve čtečce',
      'Šablony dokumentů: u dobropisu se záporně tisknou pouze množství',
      'Šablony dokumentů: faktura a externí kód na dobropisu, záporná množství/součty',
      'Šablony dokumentů: zpřístupnění certifikace a typu balení v položkách výdejky',
      'Šablony dokumentů: nastavitelná velikost QR kódu',
      'Šablony dokumentů: volitelný sloupec země původu',
      'Šablony dokumentů: drobná vylepšení / rozšíření',
      'Oprava: čtečka při naskladnění ukazuje, kde už položka je',
      'Oprava: množství balení jako Decimal/4 desetinná místa, žádné zbytky float při dělení',
      'Oprava: neomezené typy balení s nulovým množstvím možné přidávat v aplikaci',
      'Oprava: dialog hromadné země původu zůstane otevřený po zavření menu',
    ],
  },
  {
    version: '0.0.6',
    releaseDate: '2026-12-07',
    rows: [
      'Možnost tisku loga firmy v záhlaví dokumentů',
      'Vždy zobrazovat platební QR + validace náhledu faktury',
    ],
  },
  {
    version: '0.0.5',
    releaseDate: '2026-12-07',
    rows: [
      'Možnost tisku štítků ve Výdejce',
      'Bankovní účty, propojení platební metody a QR platba SPAYD',
      'Export do ABRA Flexi s rozdělením na analytické účty',
      'Zobrazení loga firmy v záhlaví aplikace',
      'Oprava: zrušení výdejky při odebrání jejího posledního řádku z OP',
      'Seřazení nabídek',
      'Přepínač pro zobrazení neaktivních zákazníků',
      'Redesign detailu zákazníka',
      'Redesign řádku příjmu položky',
    ],
  },
  {
    version: '0.0.4',
    releaseDate: '2026-12-04',
    rows: [
      'Oprava: volný přesun ze zaskladnění dokončí příchozí skladovou objednávku (#83)',
      'Generické štítky přiřazené branám objednávkového toku (TZ-39) (#85)',
      'Sjednocení stránky faktury s rozložením dokumentu (TZ-62) (#105)',
    ],
  },
  {
    version: '0.0.3',
    releaseDate: '2026-12-04',
    rows: [
      // Dobropisy (opravné daňové doklady)
      'Dobropisy: kompletní předělání – nové daňové doklady (DV/DP), seznam, detail a šablony',
      'Dobropis lze vytvořit pouze k již vyfakturovaným objednávkám',
      'Sjednocený vzhled stránky dobropisu',
      'Opraveno chaotické chování lišty akcí na stránkách faktury a dobropisu',

      // Faktury a doklady
      'Faktury: nové pole „Faktura kód“',
      'Faktury: externí kód se předvyplní z první objednávky, která ho má',
      'Faktury: v seznamech faktur je nově vidět sloupec s poznámkou',
      'Faktury: správný název faktury při fakturaci více objednávek najednou a hlavičky objednávek v dokladu',
      'Faktury: vrácené zboží se již nezapočítává do nových faktur ani do dokladu OP',
      'Doklady: DPH se nyní počítá ze souhrnů podle sazeb, ne po jednotlivých řádcích',
      'Doklady: v editoru šablon přibyl sloupec se sazbou DPH',
      'Doklady: dlouhé texty bez mezer se nově správně zalamují a text stran je zarovnán vlevo',
      'Výdejka a příjemka nově tisknou produkty, ne jednotlivé položky',

      // Objednávky
      'Objednávky: seznam lze filtrovat podle stavu fakturace a data odeslání',
      'Objednávky: filtr zákazníka se zachová v adrese stránky (po obnovení nebo sdílení odkazu)',
      'Objednávky: „Vybrat vše“ nyní správně označí všechny fakturovatelné objednávky',
      'Doprava: u objednávky lze zadat dva kontakty',
      'Tlačítko pro úpravu dopravy přesunuto do záhlaví panelu DOPRAVA',
      'Skladové objednávky: prázdné skupiny položek jsou nově popsány',
      'Opraveny příjemky, které zůstaly bez položek',

      // Tisk a štítky
      'Tisk: automatický tisk výdejky při předání objednávky do skladu',
      'Tisk: automatický tisk příjemky',
      'Tisk: neúspěšné automatické tisky výdejky a příjemky se nyní zaznamenávají do auditu',
      'Audit: nový typ záznamu pro chyby při tisku a odesílání e-mailů',
      'Tisk do PDF a nová nabídka pro výdejku a příjemku',
      'Štítky: na štítek lze vytisknout logo firmy',
      'Štítky: opraveno ořezávání malých štítků, v editoru přibyl zkušební tisk',

      // Zákazníci a e-maily
      'Zákazníci: fakturační e-maily pro zasílání faktur',
      'E-maily: vylepšené odesílání e-mailů a potvrzení objednávek',

      // Ovládání a vzhled aplikace
      'Nový režim inkognito / zákazník (skrytí interních údajů)',
      'Přepracovaná tlačítka akcí v celé aplikaci',
      'Seznamy: řazení probíhá na serveru, takže funguje správně i u velkých seznamů',
      'Formuláře: povinná pole se kontrolují před odesláním',
      'Široké tabulky se již nevysouvají mimo obrazovku',
      'Skenování: kurzor se automaticky nastaví do polí pro polohu skladu',
      'Skenování: opraveno chybné chování při opuštění obrazovky',
    ],
  },
  {
    version: '0.0.2',
    releaseDate: '2026-12-01',
    rows: [
      'Stránka detailu šarže (#62)',
      'Univerzální vyhledávač kódů - dohledání podle čárového kódu / obecného kódu otevře stránku příslušné entity (#61)',
      'Atribut čárového kódu položky pro editor štítků (#60)',
    ],
  },
  {
    version: '0.0.1',
    releaseDate: '2026-12-01',
    rows: [
      'Konfigurovatelné rozložení klíčových ukazatelů, widgety měsíčního obratu a zisku (#57, #58)',
      'Editor rozložení dokumentů s živým náhledem v nastavení, přizpůsobitelná rozložení nad pevnou základní šablonou',
      'Rozšířené možnosti editoru: hlavičkové sekce, složené atributy, čárový kód, kontaktní pole, stránkování, velikost a styl písma, výběr fontu, statické texty, čas tisku, okraje stránky, logo jako umístitelný atribut, oddělovač mezi stranami, zarovnání textu stran',
      'Šablona OP, globální nastavení stránky, bohatá patička ukotvená ke spodnímu okraji',
      'Kód dodání na výdejce (přebírá se z nadřazené objednávky)',
      'Normy produktů jako sloupec tabulky položek v editoru šablon',
      'Export a import všech šablon dokumentů jako zip (#51)',
      'Potvrzení před opuštěním editoru s neuloženými změnami (#53)',
      'Editor šablon štítků (příjemka / výdejka) (#56)',
      'Tiskový middleware (Zebra + tiskárny dokumentů) (#48)',
      'Audit tisků záznamů a odeslaných e-mailů (#52)',
      'Middleware pro e-maily (#47)',
      'Vlastní, ručně upravitelné řádky položek s přesnými součty v haléřích, úprava řádků a příznak ruční úpravy v detailu i seznamu',
      'Dialog s historií na detailu faktury a kompletní auditní záznam faktur',
      'Základní měna, kurzy, fakturační měna zákazníka, záložka měn a UI pro objednávky v cizí měně',
      'Sazba DPH na typu produktu a ceny s DPH v tiskových šablonách (#49)',
      'Katalog norem, vazba normy na produkt, doplnění ze starých metadat, zobrazení v seznamu i detailu, výběr ve formuláři a nastavení importu',
      'Zadání normy jako typ + hodnota s automatickým vytvořením neznámé normy',
      'Vyhledávání zákazníků podle názvu/kódu v panelu ceníku',
      'Zobrazení interního i zákaznického kódu',
      'Jeden společný dialog pro vytváření i úpravu položek příchozí objednávky (#54)',
      'Tlačítko automatického navýšení v panelu cen položky OV',
      'Globální nastavení koeficientu prodejní ceny',
      'Naše firma je vždy dodavatelem u prodejních objednávek/nabídek a zákazníkem u nákupních',
      'Přepracované UI skeneru pro Zebra TC72/TC73 (#55)',
      'Skládací panel sekcí (#50)',
      'Storage v paměti pro vitest, experimentální localStorage v Node překrývá jsdom (#59)',
      'Přečíslování migrací (faktury, vlastní strana) po migracích z main',
    ],
  },
  {
    version: '0.0.1.dev13',
    releaseDate: '2026-11-18',
    rows: [
      'Vratky: přijetí odeslaného zboží zpět od zákazníka, včetně skenování čárového kódu a zobrazení vrácených řádků v objednávce.',
      'Výrobní zakázky: požadavky na položky, dědění šarží a sjednocený vzhled detailu s objednávkami.',
      'Zobrazení hodnoty příjemky v seznamu i detailu, hodnota příjmu se zafixuje při vytvoření příjemky.',
      'Sledování poslední změny nákupní a základní ceny, úplný přehled cen a rychlá úprava základní ceny v dialozích položek.',
      'Sledování certifikovaného zboží: certifikát u příjemky, zobrazení certifikace šarže u příjmových i výdejových položek a varování při výdeji certifikovaného zboží na objednávku, která jej nevyžaduje.',
      'Hlídání minimální přirážky/marže u výdejek a nabídek.',
      'Vlastní kódy produktů podle zákazníka s kontrolou při potvrzení objednávky, zobrazené v detailu produktu i ve výdejkách.',
      'Sledování země původu u příjmových a výdejních objednávek, hromadné nastavení a možnost požadovat zemi původu u položek.',
      'Požadavky na položky výdejek jsou seznam omezení zobrazený formou štítků.',
      'Nefyzické typy produktů se již nevychystávají ani nepřijímají.',
      'Nové předpony kódů: „N“ pro nabídky a „V“ pro prodejní výdejky.',
      'Přeprava: hmotnost se zobrazuje v kg, cena dopravy je v UI skryta.',
      'Aplikaci lze nainstalovat jako PWA s automatickými aktualizacemi.',
      'Nové logo a sada ikon aplikace.',
    ],
  },
  {
    version: '0.0.1.dev12',
    releaseDate: '2026-11-04',
    rows: [
      'Možnost nastavení automatických periodických snapshotů.',
      'Navázaní kódů příjemek a výdejek na související objednávky.',
      'Přidání možnosti sledovat certifikované zboží pomocí šarží.',
      'Navázání dodacích údajů přijaté objednávky.',
      'Rozlišení marže, přirážka and zisku v objednávkách.',
      'Čistá separace nabídek a objednávek.',
      'Oprava: vyhledávání produktů - správné řazení',
      'Optimalizace: stavy skladů stránkují položky - oprava zobrazení velkých snapshotů.',
      'Optimalizace: oodstranění N+1 u objednávek',
    ],
  },
  {
    version: '0.0.1.dev11',
    releaseDate: '2026-10-13',
    rows: ['Přidána správa uživatelů', 'Opravy drobných chyb.'],
  },
  {
    version: '0.0.1.dev10',
    releaseDate: '2026-10-13',
    rows: [
      'Kalkulace jsou nyní oddělené do samostatného modulu.',
      'Zobrazení celního kódu a hmotnosti, validace hmotnosti při příjmu zboží.',
      'Možnost globální minimální ceny, možnost individuálního nastavení pro jednotlivé zákazníky.',
      'Volitelné pole fakturační údaje jsou skryté a zobrazí se pouze v případě potřeby.',
      'Objednávka přijatá nyní obsahuje vazbu na kontakt - pro potřeby fakturačních a dodacích údajů.',
      'Drobné opravy...',
    ],
  },
  {
    version: '0.0.1.dev9',
    releaseDate: '2026-10-07',
    rows: [
      'Změna jednotky váhy na kg',
      'Možnost opravit celní kód a váhu + kontrola a validace při příjmu.',
    ],
  },
  {
    version: '0.0.1.dev8',
    releaseDate: '2026-10-07',
    rows: ['Menší opravy.'],
  },
  {
    version: '0.0.1dev7',
    releaseDate: '2026-09-30',
    rows: ['Možnost importu dat ze systému Vlawoj.'],
  },
  {
    version: '0.0.1dev6',
    releaseDate: '2026-07-31',
    rows: [
      'Přidán modul výrobních požadavků.',
      'Přidána možnost poznámky u položky příchozí objednávky.',
      'Úprava číselných řad.',
      'Je možné přidat do objednávky více položek stejného produktu.',
      'Oprava: vyhledávání zobrazí uzavřené objednávky.',
      'Oprava: expedované položky zmizí ze skladu.',
      'Oprava součtu celkové hmotnosti.',
    ],
  },
  {
    version: '0.0.1dev5',
    releaseDate: '2026-06-11',
    rows: [
      'Přidána možnost libovolného přesunu zboží mezi skladovými místy (nejen přesun pomocí čárového kódu).',
      'Zobrazení nedávných pohybů zboží na domovské stránce (widget "Nedávné pohyby zboží").',
      'Oprava widgetů statistiky.',
    ],
  },
  {
    version: '0.0.1dev4',
    releaseDate: '2026-05-19',
    rows: [
      'Vylepšené vyhledávání produktů při výdeji zboží (výdejka), přehlednější zobrazení variant a jejich skladových zásob.',
      'Přidána možnost správy šarží. Šarže lze přiřazovat ke VŠEM typům skladových položek a následně filtrovat při výdeji zboží (výdejka).',
      'Nastavení monitoringu (Sentry).',
    ],
  },
  {
    version: '0.0.1dev3',
    releaseDate: '2026-05-14',
    rows: [
      'Koncept vydané objednávky se nyní nazývá "Kalkulace" a má svoji vlastní číselnou řadu.',
      'Přidána správa čárových kódů pro produkty, včetně možnosti nastavení primárního čárového kódu (např. pro tisk).',
      '[preview] Úprava dialogu pro vydávání zboží (výdejka), vyhledávání produktů nyní probíhá podle kódu + částečný výdej.',
    ],
  },
  {
    version: '0.0.1dev2',
    releaseDate: '2026-05-07',
    rows: [
      'Přidána možnost zakázání slevových skupin pro konkrétní produkt.',
      'Sledování ceny při výdeji zboží (cena zboží v okamžiku, kdy je skladová položka přiřazena).',
      'Oprava: přijaté objednávky je možné libovolně editovat dokud není daná objednávka vyfakturována.',
    ],
  },
  {
    version: '0.0.1dev1',
    releaseDate: '2026-04-30',
    rows: [
      'Přidána možnost ukládání skladových snapshotů (stav skladu v konkrétním okamžiku).',
      'Přidána možnost filtrování přijatých objednávek podle zákazníka.',
      'Přidána možnost nastavení výchozí tiskárny pro tisk dokladů.',
      'Oprava: vydané objednávky je možné libovolně editovat dokud není vytvořen skladový doklad (příjemka).',
      'Oprava: správné načtení aplikace po přihlášení, už není potřeba vždy manuálně obnovit (refresh) stránku.',
    ],
  },
]

export const useVersion = () => {
  const lastAcknowledgedVersion = useLocalStorage<string>(STORAGE_KEY, '')

  const getPendingChangelogEntries = (acknowledgedVersion?: string | null) => {
    if (!acknowledgedVersion) {
      return CHANGELOG_ENTRIES
    }

    const lastAcknowledgedIndex = CHANGELOG_ENTRIES.findIndex(
      ({ version }) => version === acknowledgedVersion,
    )

    if (lastAcknowledgedIndex === 0) {
      return []
    }

    if (lastAcknowledgedIndex === -1) {
      return CHANGELOG_ENTRIES
    }

    return CHANGELOG_ENTRIES.slice(0, lastAcknowledgedIndex)
  }

  const pendingChangelogEntries = computed(() =>
    getPendingChangelogEntries(lastAcknowledgedVersion.value),
  )

  const syncLatestAcknowledgedVersion = () => {
    lastAcknowledgedVersion.value = APP_VERSION
  }

  return {
    lastAcknowledgedVersion,
    pendingChangelogEntries,
    syncLatestAcknowledgedVersion,
  }
}
