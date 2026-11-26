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
