"""Syklusstripa på lokalitetssiden (økt 16c).

Stripa er et spørsmål mot tidsaksen (`tidsakse.stripelag()`), ikke en egen
utregning i nettsted.py. Prøvene her holder det bygde nettstedet mot
tidsaksen, celle for celle.

Prøvene mot portens bygg trenger et bygget nettsted (`HAVBRUK_NETTSTED`)
OG datarepoet ved siden av kodrepoet, og hoppes over uten. Bygget og
datarepoet må være fra samme lusetalluke: porten bygger rett før, så der
er de det.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import polars as pl
import pytest

import tidsakse
from analyse import kjoringslogg
from core import paths, snapshot

DATAREPO = Path(__file__).resolve().parent.parent.parent / "havbruk-radar-data" / "data"
NETTSTED = Path(os.environ.get("HAVBRUK_NETTSTED", "") or "/finnes-ikke")
trenger_bygg = pytest.mark.skipif(
    not (NETTSTED / "lokalitet").is_dir()
    or not (DATAREPO / "raw" / "lusetall").exists(),
    reason="trenger HAVBRUK_NETTSTED med lokalitetssider og datarepoet ved siden av")


@pytest.fixture(scope="module")
def stripelaget(tmp_path_factory) -> tidsakse.Stripelag:
    """Stripa slik tidsaksen sier den, lest av datarepoet. Én gang."""
    import nettsted
    mp = pytest.MonkeyPatch()
    mp.setattr(snapshot, "RAW_DIR", DATAREPO / "raw")
    mp.setattr(paths, "ARKIV_DIR", DATAREPO / "arkiv")
    mp.setattr(nettsted, "DATA_DIR", DATAREPO)
    try:
        lag = tidsakse.stripelag(logg=kjoringslogg.Kjoringslogg(
            "stripeprove", tmp_path_factory.mktemp("stripe") / "x.log"))
    finally:
        mp.undo()
    siste = _siste_uke_i_bygget()
    if siste != lag.siste_uke:
        pytest.skip(f"bygget er fra lusetalluke {siste}, datarepoet fra "
                    f"{lag.siste_uke}: bygg på nytt")
    return lag


def _lokalitetssider() -> list[Path]:
    return sorted((NETTSTED / "lokalitet").glob("*/index.html"),
                  key=lambda p: int(p.parent.name))


def _siste_uke_i_bygget() -> str:
    """Mandagen i «Siste komplette uke» på den første lokalitetssiden som
    har linja."""
    for fil in _lokalitetssider():
        m = re.search(r'Siste komplette uke: <time datetime="(\d{4}-\d{2}-\d{2})"',
                      fil.read_text(encoding="utf-8"))
        if m:
            return m.group(1)
    return ""


# ------------------------------------------------- «Samme uke» (tillegg 6)

MAANEDSTABELL = re.compile(r'<table id="biomasselag-maaned".*?</table>', re.S)
BW_CELLE = re.compile(
    r'<td data-felt="brakklagt"[^>]*data-gjelder="(\d{4}-\d{2}-\d{2})"[^>]*>'
    r'\s*([^<]*?)\s*<', re.S)


@trenger_bygg
def test_samme_uke_viser_barentswatch_bare_innenfor_lusetellingen(stripelaget):
    """«Samme uke» i månedsrapportene følger samme regel som «Tilstanden
    nå» og stripa: BarentsWatchs «brakklagt» står bare for en uke der
    tidsaksen sier fisk eller brakk, aldri «utenfor».

    MÅLT 26.11.2026 på bygget av 75d71d9: 158 celler på 67 sider viste
    «brakklagt» for en uke utenfor tellingen. Lilleelv (11411) og
    Hendneset (10204) er to av dem, og har ingen slik kolonne nå.
    """
    grunn = {(a, b): c for a, b, c in stripelaget.tabell.select(
        "lokalitet", "mandag", "stripe__grunn").iter_rows()}
    funn, celler = [], 0
    for fil in _lokalitetssider():
        tabell = MAANEDSTABELL.search(fil.read_text(encoding="utf-8"))
        for dato, vist in BW_CELLE.findall(tabell.group()) if tabell else ():
            celler += 1
            g = grunn.get((fil.parent.name, dato))
            ventet = {"brakk": "brakklagt", "fisk": "ikke brakklagt"}.get(g)
            if " ".join(vist.split()) != ventet:
                funn.append((fil.parent.name, dato, g, vist))
    assert celler > 1000, f"prøven har ikke sett kolonnen: {celler} celler"
    assert not funn, f"{len(funn)} celler: {funn[:6]}"
    for loknr in ("11411", "10204"):
        side = (NETTSTED / "lokalitet" / loknr / "index.html").read_text("utf-8")
        tabell = MAANEDSTABELL.search(side)
        assert tabell and "Samme uke" not in tabell.group(), loknr
        assert 'data-felt="brakklagt"' not in tabell.group(), loknr


# ------------------------------- tabellen uten ett eneste lusetall (tillegg 8)

LUSETABELL = '<table id="lusetall-uke"'


def _tall_i_nedlastingen(mappe: Path) -> int:
    """Uker med et lusetall i CSV-en ved siden av siden: kildens verdier."""
    import csv
    linjer = [l for l in (mappe / "lusetall.csv").read_text("utf-8").splitlines()
              if not l.startswith("#")]
    return sum(1 for rad in csv.DictReader(linjer) if rad["voksne_hunnlus"].strip())


@trenger_bygg
def test_tabellen_over_52_uker_staar_bare_der_det_finnes_et_lusetall():
    """En lokalitet uten ett eneste lusetall har ingen tabell over de siste
    52 ukene. Kildens verdier står i nedlastingene, og siden lenker dit
    fra linja som bærer ankeret `#lusetall-uke`.

    Dirdal (10131): 774 av 774 uker hos BarentsWatch uten tall. Holdt mot
    nedlastingen ved siden av hver side, som er kildens verdier.
    """
    med = uten = 0
    feil = []
    for fil in _lokalitetssider():
        side = fil.read_text(encoding="utf-8")
        tall = _tall_i_nedlastingen(fil.parent)
        har_tabell = LUSETABELL in side
        med += har_tabell
        uten += not har_tabell
        if har_tabell != (tall > 0):
            feil.append((fil.parent.name, tall, har_tabell))
        if side.count('id="lusetall-uke"') != 1:
            feil.append((fil.parent.name, "ankeret", side.count('id="lusetall-uke"')))
        if not har_tabell and not re.search(
                r'<p class="etikettlinje" id="lusetall-uke">Kildens verdier for alle '
                r'ukene:.*?\.xlsx.*?\.zip', side, re.S):
            feil.append((fil.parent.name, "linja med nedlastingene mangler"))
    assert not feil, f"{len(feil)} sider: {feil[:6]}"
    assert med > 900 and uten > 500, (med, uten)
    dirdal = (NETTSTED / "lokalitet" / "10131" / "index.html").read_text("utf-8")
    assert LUSETABELL not in dirdal and "Tabell, siste" not in dirdal
    assert _tall_i_nedlastingen(NETTSTED / "lokalitet" / "10131") == 0
