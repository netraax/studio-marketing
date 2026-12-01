"""Convertit un export CSV reel de l'interface Google Ads web vers la projection stricte.

Ce module comble l'ecart documente en phase 2 : normalize_report exige une projection
canonique qu'aucun utilisateur ne peut produire directement. L'interface Google Ads
produit un CSV localise (FR/EN) avec lignes de titre, ligne Total, noms de colonnes
localises, couts en unites monetaires et separateurs decimaux dependant de la locale.

Philosophie inchangee : REJETER plutot que deviner. Toute ambiguite, tout format non
reconnu exactement, toute incoherence est refusee avec une erreur explicite. Le resultat
est re-injecte dans normalize_report qui reste le validateur final (defense en profondeur).

Limites honnetes : mapping fixture-verified contre la documentation Google Ads, PAS
live-verified contre un export reel de compte. A valider sur export reel lors de la
premiere utilisation ; toute variante inconnue doit etre ajoutee explicitement, jamais
devinee. L'export doit inclure la colonne ID de campagne (non incluse par defaut dans
l'interface) — l'utilisateur doit l'ajouter avant telechargement.
"""
import csv
import hashlib
import io
import re
from decimal import Decimal, InvalidOperation

MAX_BYTES = 2_000_000
MAX_ROWS = 10000

# Colonnes canoniques -> noms localises documentes (interface web Google Ads).
# Exact-match uniquement ; aucune correspondance floue.
_COLUMNS = {
    "date": {"en": ("Date",), "fr": ("Date",)},
    "campaign_id": {"en": ("Campaign ID",), "fr": ("ID de campagne",)},
    "campaign_type": {"en": ("Campaign type",), "fr": ("Type de campagne",)},
    "currency": {"en": ("Currency code",), "fr": ("Code devise",)},
    "impressions": {"en": ("Impr.", "Impressions"), "fr": ("Impr.", "Impressions")},
    "clicks": {"en": ("Clicks",), "fr": ("Clics",)},
    "cost": {"en": ("Cost",), "fr": ("Coût",)},
    "conversions": {"en": ("Conversions",), "fr": ("Conversions",)},
}
_REQUIRED = tuple(_COLUMNS)

_CHANNEL_TYPES = {
    "en": {"Search": "SEARCH"},
    "fr": {"Réseau de recherche": "SEARCH", "Réseau de Recherche": "SEARCH"},
}


def _reject(reason):
    raise ValueError(f"Google Ads UI export rejected: {reason}")


def _decode(raw):
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_BYTES:
        _reject("invalid size")
    for enc in ("utf-8-sig",):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            _reject("not valid UTF-8 (export as CSV, not Excel)")
    _reject("undecodable")


def _locale_config(locale):
    if locale == "en":
        return {"delimiter": ",", "decimal": ".", "names": "en"}
    if locale == "fr":
        return {"delimiter": ";", "decimal": ",", "names": "fr"}
    _reject("locale must be declared explicitly: 'fr' or 'en'")


def _find_header(lines, cfg):
    """Localise la ligne d'en-tete exacte parmi les lignes de titre."""
    wanted = {}
    for key in _REQUIRED:
        for name in _COLUMNS[key][cfg["names"]]:
            wanted[name] = key
    for idx, line in enumerate(lines[:15]):
        cells = [c.strip() for c in line.split(cfg["delimiter"])]
        matched = {wanted[c]: i for i, c in enumerate(cells) if c in wanted}
        if len(matched) == len(_REQUIRED):
            if len(cells) != len(set(cells)):
                _reject("duplicate column")
            return idx, matched, len(cells)
    _reject(f"header row not found (missing localized columns, locale {cfg['names']})")


def _parse_date(raw):
    """ISO strict ou FR jj/mm/aaaa ; les formats ambigus US sont refuses."""
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        return raw
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", raw)
    if m:
        d, mo, y = int(m[1]), int(m[2]), int(m[3])
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return f"{y:04d}-{mo:02d}-{d:02d}"
    _reject(f"unsupported or ambiguous date '{raw}'")


def _parse_units(raw, cfg):
    """Unites monetaires locales -> micros exacts. Aucun separateur de milliers accepte."""
    if not raw or any(ch in raw for ch in " \u202f\u00a0€$£"):
        _reject(f"cost contains spaces or currency symbol: '{raw}'")
    dec = cfg["decimal"]
    other = "." if dec == "," else ","
    if other in raw:
        _reject(f"unexpected decimal separator in '{raw}'")
    if not re.fullmatch(r"[0-9]{1,9}(?:" + re.escape(dec) + r"[0-9]{1,2})?", raw):
        _reject(f"invalid cost '{raw}'")
    try:
        micros = int((Decimal(raw.replace(dec, ".")) * 1_000_000).to_integral_exact())
    except (InvalidOperation, ValueError):
        _reject(f"cost precision beyond micros: '{raw}'")
    return str(micros)


def _parse_count(raw):
    if not re.fullmatch(r"[0-9]{1,15}", raw or ""):
        _reject(f"invalid integer metric '{raw}'")
    return raw


def _parse_conversions(raw, cfg):
    dec = cfg["decimal"]
    if not re.fullmatch(r"[0-9]{1,9}(?:" + re.escape(dec) + r"[0-9]{1,2})?", raw or ""):
        _reject(f"invalid conversions '{raw}'")
    return str(Decimal(raw.replace(dec, ".")))


def convert_ui_export(raw, *, locale, account_id):
    """Convertit l'export UI en CSV de projection stricte. Retourne (bytes, meta).
    account_id est fourni par l'appelant de confiance : l'export UI ne contient pas
    l'identifiant compte ligne par ligne. Meme contrat que normalize_report."""
    if not isinstance(account_id, str) or not re.fullmatch(r"[0-9]{10}", account_id):
        _reject("invalid customer ID")
    cfg = _locale_config(locale)
    text = _decode(raw)
    if "\x00" in text:
        _reject("NUL bytes (UTF-16 export?)")
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    hidx, colmap, width = _find_header(lines, cfg)
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["segments.date", "customer.id", "customer.currency_code", "campaign.id",
                     "campaign.advertising_channel_type", "metrics.impressions", "metrics.clicks",
                     "metrics.cost_micros", "metrics.conversions"])
    count = 0
    for line in lines[hidx + 1:]:
        if not line.strip():
            continue
        cells = [c.strip() for c in line.split(cfg["delimiter"])]
        first = cells[0] if cells else ""
        if first.lower().startswith("total"):
            break  # fin des donnees ; tout contenu ulterieur est ignore apres verification
        if count >= MAX_ROWS or len(cells) != width:
            _reject("row limit or inconsistent width")
        def cell(key):
            return cells[colmap[key]]
        channel = cell("campaign_type")
        mapped = _CHANNEL_TYPES[cfg["names"]].get(channel)
        if mapped is None:
            _reject(f"unsupported channel type '{channel}' (Search only)")
        writer.writerow([_parse_date(cell("date")), account_id, cell("currency"),
                         _parse_count(cell("campaign_id")), mapped,
                         _parse_count(cell("impressions")), _parse_count(cell("clicks")),
                         _parse_units(cell("cost"), cfg), _parse_conversions(cell("conversions"), cfg)])
        count += 1
    if count == 0:
        _reject("no data rows (missing data is not zero)")
    payload = out.getvalue().encode()
    return payload, {"rows": count, "source_sha256": hashlib.sha256(raw).hexdigest(),
                     "locale": locale, "adapter": "google_ads_ui_export_v1"}
