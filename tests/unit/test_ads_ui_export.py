"""Robustesse de la conversion des exports UI Google Ads — entrees hostiles incluses."""
import pytest
from engine.ads.ui_export import convert_ui_export
from engine.ads.report_import import normalize_report

ACCT = "1234567890"

FR = (
    "Rapport Campagne\n"
    "1 nov. 2026 - 2 nov. 2026\n"
    "\n"
    "Date;ID de campagne;Type de campagne;Code devise;Impr.;Clics;Coût;Conversions\n"
    "01/11/2026;123;Réseau de recherche;EUR;1000;25;12,34;1,5\n"
    "02/11/2026;123;Réseau de recherche;EUR;800;20;0,50;0\n"
    "Total;;;\n"
)
EN = (
    "Campaign report\n"
    "Nov 1, 2026 - Nov 2, 2026\n"
    "\n"
    "Date,Campaign ID,Campaign type,Currency code,Impr.,Clicks,Cost,Conversions\n"
    "2026-11-01,123,Search,EUR,1000,25,12.34,1.5\n"
    "2026-11-02,123,Search,EUR,800,20,0.5,0\n"
    "Total\n"
)

SCOPE = dict(project_id="demo", account_id=ACCT, campaign_ids=["123"],
             start="2026-11-01", end="2026-11-02", account_timezone="Europe/Paris",
             data_nature="fixture")


def convert(text, locale, account_id=ACCT):
    return convert_ui_export(text.encode(), locale=locale, account_id=account_id)


def test_fr_export_roundtrip_through_strict_validator():
    payload, meta = convert(FR, "fr")
    data = normalize_report(payload, **SCOPE)
    r0, r1 = data["rows"]
    assert r0["cost_micros"] == 12340000  # 12,34 EUR exacts
    assert r1["cost_micros"] == 500000    # 0,50 EUR exacts
    assert r0["date"] == "2026-11-01"     # jj/mm/aaaa -> ISO
    assert r0["google_ads_conversions"] == "1.5"
    assert r1["google_ads_conversions"] == "0"  # zero observe conserve
    assert data["coverage_complete"]
    assert meta["rows"] == 2 and meta["locale"] == "fr"


def test_en_export_roundtrip():
    payload, meta = convert(EN, "en")
    data = normalize_report(payload, **SCOPE)
    assert data["rows"][0]["cost_micros"] == 12340000
    assert data["coverage_complete"]
    assert meta["locale"] == "en"


def test_conversion_is_deterministic():
    a, b = convert(FR, "fr"), convert(FR, "fr")
    assert a[0] == b[0] and a[1]["source_sha256"] == b[1]["source_sha256"]


@pytest.mark.parametrize("text,locale", [
    (FR.replace("12,34", "1 234,56"), "fr"),          # separateur de milliers
    (FR.replace("12,34", "12,34 €"), "fr"),           # symbole monetaire
    (FR.replace("12,34", "12.34"), "fr"),             # mauvais separateur decimal
    (FR.replace("12,34", "-12,34"), "fr"),            # cout negatif
    (FR.replace("12,34", "12,345"), "fr"),            # precision excessive
    (EN.replace("12.34", "1,234.56"), "en"),          # milliers anglais
    (FR.replace("01/11/2026", "2026-11-01x"), "fr"),  # date corrompue
    (FR.replace("1,5", "NaN"), "fr"),                 # conversions non numeriques
    (FR.replace("1000", "1000.5"), "fr"),             # impressions fractionnaires
    (FR.replace("Réseau de recherche", "Display"), "fr"),  # canal non Search
    (FR.replace("123;", "abc;"), "fr"),               # id campagne non numerique
    (FR.replace("Date;", "Dat;"), "fr"),             # homoglyphe cyrillique  dans l'en-tete
    (FR.replace("Date;", "Date;Date;").replace(";Conversions\n", ";Conversions;X\n"), "fr"),
    (FR.replace("12,34;1,5", "12,34;1,5;EXTRA"), "fr"),  # largeur incoherente
    ("", "fr"),                                        # vide
    ("Date;ID de campagne\n", "fr"),                   # en-tete incomplet
    (FR.replace("Coût", "Cost"), "fr"),                # colonne EN dans export FR
])
def test_hostile_or_invalid_inputs_rejected(text, locale):
    with pytest.raises(ValueError):
        convert(text, locale)


def test_utf16_rejected():
    with pytest.raises(ValueError):
        convert_ui_export(FR.encode("utf-16"), locale="fr", account_id=ACCT)


def test_locale_must_be_explicit():
    with pytest.raises(ValueError):
        convert(FR, None)
    with pytest.raises(ValueError):
        convert(FR, "de")  # locale non supportee: jamais devinee


def test_wrong_locale_rejected():
    # un export FR avec locale EN: le delimiteur ; n'existe pas en EN -> en-tete introuvable
    with pytest.raises(ValueError):
        convert(FR, "en")


def test_account_id_validation():
    with pytest.raises(ValueError):
        convert(FR, "fr", account_id="123")  # pas 10 chiffres


def test_ambiguous_date_caught_downstream_by_window():
    """Limite honnete : 11/01/2026 est une date FR syntaxiquement valide (11 janvier).
    Aucun parseur ne peut detecter une inversion jour/mois quand jour <= 12. La protection
    reelle est la fenetre declaree dans normalize_report : la date inversee tombe hors
    periode et l'import est rejeté en bout de chaine."""
    payload, _ = convert(FR.replace("01/11/2026", "11/01/2026"), "fr")
    with pytest.raises(ValueError):
        normalize_report(payload, **SCOPE)


def test_size_limit():
    with pytest.raises(ValueError):
        convert_ui_export(b"x" * 2_000_001, locale="fr", account_id=ACCT)


def test_missing_rows_is_not_zero():
    header_only = "\n".join(FR.split("\n")[:4]) + "\n"
    with pytest.raises(ValueError):
        convert(header_only, "fr")
