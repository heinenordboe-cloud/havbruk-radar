"""Ordene leseren ikke kan, står ikke i synlig tekst (R1c punkt 2).

BRIEF.md: «Kort, vanlig norsk. Ingen interne ord i synlig tekst», og
«Detaljer ligger bak <details>: hash, stempel, metode». Leseren er en
leder hos en leverandør til havbruket. Han kan MTB, klarert, brakklagt,
lokalitet, tillatelse, produksjonsområde, trafikklys, hunnlus,
tiltaksgrense, utsett, fasit og påstand. Han kan ikke sjekksum, sha256,
stempel, Bitcoin-blokk, henting eller øyeblikksbilde.

`ORD` er venstre kolonne i ordlista fra oppdraget 03.12.2026, med ordet
som står i stedet. Prøven feller et bygg når et av dem står i teksten en
leser møter uten å åpne noe: utenfor <details>, nedlastinger, filnavn og
«Siter» (`tests.test_raakoder.synlig_utenfor_details`, som også leser
<title>, beskrivelsen og aria-label). Et treff som er riktig der det
står, får unntak med grunn i `UNNTAK`. Et unntak som ikke lenger treffer
noe, feller prøven: da skal det ut.

MÅLT 07.12.2026 med `telling()` under, treff per ord i bygget av f967ef5
(før R1c) og i bygget med denne prøven: tallene står i commit-meldingen.

Den siste prøven trenger et bygget nettsted (`HAVBRUK_NETTSTED`) og
kjøres i porten.
"""
import re
from collections import Counter

from tests.test_raakoder import (sider_i_bygget, synlig_i_bygget,
                                 synlig_utenfor_details, trenger_bygg)

# Ordet leseren ikke kan -> (mønsteret, ordet som står i stedet).
ORD: dict[str, tuple[str, str]] = {
    "forseglet, forsegling": (r"\bforsegl\w*", "låst, låst før svaret var kjent"),
    "sjekksum": (r"\bsjekksum\w*", "bak <details> og i «Siter»"),
    "sha256": (r"\bsha-?256\b", "bak <details> og i «Siter»"),
    "fingeravtrykk": (r"\bfingeravtrykk\w*", "bak <details> og i «Siter»"),
    "stempel": (r"\b(?:tids)?stemp(?:el|l)\w*", "bare i «Kontroller selv» og på /om/"),
    "Bitcoin": (r"\bbitcoin\w*", "bare i «Kontroller selv» og på /om/"),
    "OpenTimestamps": (r"\bopentimestamps\b", "bare i «Kontroller selv» og på /om/"),
    "henting": (r"\bhenting\w*", "Sist oppdatert; Endringer siden vi begynte å følge med"),
    "Hentet N ganger": (r"\bhentet\s+\d[\d\s]*gang(?:er)?\b", "tellingen bak <details>"),
    "Observert av Kystloggen": (r"\bobservert av kystloggen\b",
                                "Endringer siden vi begynte å følge med"),
    "Øyeblikksbilde": (r"\bøyeblikksbilde\w*", "Uke N"),
    "tomrom": (r"\btomrom\w*", "tom"),
    "hårstrek": (r"\bhårstrek\w*", "tynn strek"),
    "uforklart": (r"\buforklart\w*", "ikke rapportert"),
    "avgjort": (r"\bavgjort\w*", "har fått svar"),
    # «SKÅRES», IKKE «SKÅR…». Skåren (10216) og Skårliodden (34137) er
    # lokaliteter: MÅLT 07.12.2026 traff `skår\w*` 44 steder på 36 sider
    # i bygget av f6cb89b, og alle var de to navnene.
    "skåres ikke": (r"\bskår(?:es|ing\w*)\b", "telles ikke"),
    "Prøvetype": (r"\bprøvetype\w*", "På prøve"),
    "Konfidens": (r"\bkonfidens\w*", "Sannsynlighet"),
    # Bare i kildelinja, der «regnet» står alene etter prikken.
    "· regnet": (r"·\s*regnet\b(?!\s+ut\s+av\s+oss)", "· regnet ut av oss"),
    "av nøkkelen": (r"\bav nøkkelen\b", "av fordelingsnøkkelen"),
}
MONSTRE = {navn: re.compile(m, re.I) for navn, (m, _) in ORD.items()}

# UNNTAK, med grunn: (ordet, siden) der treffet er riktig der det står.
UNNTAK: dict[tuple[str, str], str] = {}


def treff(tekst: str) -> Counter:
    """Hvor mange ganger hvert ord i `ORD` står i en tekst."""
    return Counter({navn: n for navn, m in MONSTRE.items()
                    if (n := len(m.findall(tekst)))})


def sidetype(rel: str) -> str:
    """Sidetypen, lest av adressen: «lokalitet», «kommune», «uke» …"""
    deler = rel.split("/")
    if rel == "index.html":
        return "forside"
    if deler[0] == "endringer":
        return "uke" if len(deler) > 2 else "endringer"
    if deler[0] == "fasiten":
        return "fasiten"
    return deler[0].removesuffix(".html")


def telling(sider) -> dict[str, Counter]:
    """ord -> sidetype -> treff, for (adresse, synlig tekst)-par. Brukes av
    prøven under og av målingen til rapporten."""
    ut: dict[str, Counter] = {navn: Counter() for navn in ORD}
    for rel, tekst in sider:
        for navn, n in treff(tekst).items():
            ut[navn][sidetype(rel)] += n
    return ut


# ------------------------------------------------------------ mønstrene


def test_moenstrene_kjenner_igjen_ordene_fra_03_12():
    """Feilen, laget med vilje: linjene slik de sto 03.12.2026."""
    for navn, linje in {
        "forseglet, forsegling": "Anslagene ble forseglet før fordelingen, 12.10.2026",
        "sjekksum": "30.11.2026 · sjekksum efe1c088…0000",
        "sha256": "Fingeravtrykk (sha256): efe1c088",
        "fingeravtrykk": "Fingeravtrykk (sha256): efe1c088",
        "stempel": "Stempelet åpnes ikke på maskinen din.",
        "Bitcoin": "Bitcoin-blokk 921 044",
        "OpenTimestamps": "stemplet med OpenTimestamps",
        "henting": "Siste henting 30. november 2026",
        "Hentet N ganger": "Hentet 13 ganger",
        "Observert av Kystloggen": "Observert av Kystloggen Endringer vi har sett",
        "Øyeblikksbilde": "Øyeblikksbilde uke 49, 2026",
        "tomrom": "tomrom: ingen rapport",
        "hårstrek": "hårstrek: målt null",
        "uforklart": "27 uforklart",
        "avgjort": "0 av 12 uker avgjort",
        "skåres ikke": "Skåres ikke: kilden fyller ikke feltet",
        "Prøvetype": "Prøvetype",
        "Konfidens": "Konfidens 75 %",
        "· regnet": "Fiskeridir. · 31.08.2026 · regnet",
        "av nøkkelen": "3,8478 % av nøkkelen 01.09.2026",
    }.items():
        assert treff(linje)[navn] >= 1, navn
    assert set(MONSTRE) == set(ORD)


def test_ordene_som_staar_i_stedet_slipper_gjennom():
    """Teksten slik den står etter R1c, og navn som ligner et av ordene."""
    for linje in (
        "Anslagene ble låst før fordelingen, 12.10.2026 og 09.11.2026.",
        "Sist oppdatert 30. november 2026 · Slik samler vi inn",
        "Endringer siden vi begynte å følge med (17. august 2026)",
        "tom: ingen rapport tynn strek: målt null",
        "Uker uten tall 217 · 190 brakklagt, 27 ikke rapportert",
        "13 har fått svar: 9 traff, 4 bom. Telles ikke: kilden fyller ikke feltet.",
        "På prøve · Sannsynlighet 75 %",
        "Fiskeridir. · 31.08.2026 og 07.09.2026 · regnet ut av oss",
        "3,8478 % av fordelingsnøkkelen 01.09.2026",
        "Data hentet 30. november 2026 kl. 16.40 UTC (uke 49).",
        "Skåren, lokalitet 10216 · Skårliodden, lokalitet 34137",
        "0,023 prosentpoeng fra nøkkelen 01.09.2025",
    ):
        assert not treff(linje), (linje, dict(treff(linje)))


def test_det_som_staar_bak_et_klikk_eller_i_siter_teller_ikke():
    side = """<html><head><title>Kyrøyene</title></head><body>
      <p>Fisk: ukjent nå</p>
      <details><summary>Bevis</summary><p>sha256 efe1c088, stemplet med
        OpenTimestamps i en Bitcoin-blokk</p></details>
      <details open data-lukk-ved-js><summary><h2>Slik leser du tallene</h2></summary>
        <details><summary>Bevis og sjekksum</summary><p>Summen</p></details></details>
      <p class="siterbar">Kystloggen (2026). Uke 49, sjekksum efe1…0000.</p>
      <a href="/fasiten/x.ots" download>Stempelet</a>
      <div class="visuelt-skjult" aria-hidden="true"><span>fasit anslag låst forseglet</span></div>
      </body></html>"""
    assert not treff(synlig_utenfor_details(side))
    # Og det samme ordet i åpen tekst telles.
    assert treff(synlig_utenfor_details(side.replace(
        "<p>Fisk: ukjent nå</p>", "<p>stemplet med OpenTimestamps</p>"))) == {
            "stempel": 1, "OpenTimestamps": 1}


# ------------------------------------------------- mot portens bygg


@trenger_bygg
def test_ingen_side_i_bygget_har_et_ord_leseren_ikke_kan():
    funn: dict[tuple[str, str], int] = {}
    sett = 0
    for rel in sider_i_bygget():
        sett += 1
        for navn, n in treff(synlig_i_bygget(rel)).items():
            funn[(navn, rel)] = n
    assert sett > 100, "fant ikke sidene"
    uventet = {k: n for k, n in funn.items() if k not in UNNTAK}
    per_ord = Counter()
    for (navn, _), n in uventet.items():
        per_ord[navn] += n
    assert not uventet, (
        f"{sum(per_ord.values())} treff på {len(uventet)} sider: {dict(per_ord)}; "
        f"de første: {sorted(uventet)[:6]}")
    ubrukt = sorted(set(UNNTAK) - set(funn))
    assert not ubrukt, f"unntak som ikke lenger treffer noe: {ubrukt}"
