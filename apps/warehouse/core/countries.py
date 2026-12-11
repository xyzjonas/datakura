"""ISO 3166-1 alpha-2 country codes (origin country tracking)."""

from babel import Locale

COUNTRY_CODES: frozenset[str] = frozenset(
    """
    AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM
    BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX
    CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG
    GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR
    IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV
    LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE
    NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO
    RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF
    TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF
    WS YE YT ZA ZM ZW
    """.split()
)


def normalize_country_code(value: str | None) -> str | None:
    """Upper-case + validate an ISO code; empty/None -> None. Raises ValueError."""
    if value is None:
        return None
    code = value.strip().upper()
    if not code:
        return None
    if code not in COUNTRY_CODES:
        raise ValueError(f"'{value}' is not a valid ISO 3166-1 alpha-2 country code.")
    return code


_TERRITORIES = {lang: Locale(lang).territories for lang in ("cs", "en")}


def country_name(code: str | None, lang: str = "cs") -> str | None:
    """Name of an ISO country in `lang` (cs | en, CLDR); empty -> None, unknown -> the code."""
    if not code or not code.strip():
        return None
    code = code.strip().upper()
    return _TERRITORIES[lang].get(code, code)


def country_name_cs(code: str | None) -> str | None:
    """Czech country name of an ISO code (CLDR); empty -> None, unknown -> the code."""
    return country_name(code, "cs")
