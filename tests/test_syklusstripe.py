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


# ====================================================== stripa, uten bygg
#
# Syntetiske uker i tidsaksens form, så prøvene kjører overalt. Hver uke er
# en rad med `tidsakse.STRIPEKOLONNER`.

import datetime as dt        # noqa: E402

import nettsted              # noqa: E402
import publiseringsvakt      # noqa: E402
import visningsord           # noqa: E402
from tests.test_nettsted import _side, _uke_raa   # noqa: E402

START = "2012-01-02"                # mandag i uke 1, 2012


def _uker(*strekk: tuple, start: str = START) -> list[dict]:
    """Rader for sammenhengende uker: hvert strekk er (antall, grunn, og
    resten av feltene som nøkkelord)."""
    ut, d = [], dt.date.fromisoformat(start)
    for antall, grunn, *rest in strekk:
        ekstra = rest[0] if rest else {}
        for _ in range(antall):
            rad = {k: None for k in tidsakse.STRIPEKOLONNER}
            rad.update(lokalitet="10001", mandag=d.isoformat(),
                       stripe__grunn=grunn)
            if grunn == "fisk":
                rad.update(stripe__lus="under", lus__voksne_hunnlus="0.1",
                           sjo__lusegrense="0.5")
            rad.update({(k if "__" in k else f"stripe__{k}"): v
                        for k, v in ekstra.items()})
            ut.append(rad)
            d += dt.timedelta(weeks=1)
    return ut


def _data(rader: list[dict], behandling=("2012-01-02", "2023-12-25"),
          siste: str | None = None) -> nettsted.Stripedata:
    skjema = {k: pl.Utf8 for k in tidsakse.STRIPEKOLONNER}
    ramme = pl.DataFrame([{k: r.get(k) for k in skjema} for r in rader], schema=skjema)
    return nettsted.Stripedata({"10001": ramme},
                               siste_uke=siste or rader[-1]["mandag"],
                               behandling=behandling)


def _stripe(rader: list[dict], **kw) -> dict:
    return nettsted.syklusstripe(rader, _data(rader, **kw))


def _med_tall(n: int, verdi: str = "0.3", grense: str = "0.5", **ekstra) -> tuple:
    """Et strekk fiskeuker med lusetall og grense, slik tidsaksen bærer dem."""
    return (n, "fisk", {"lus__voksne_hunnlus": verdi, "sjo__lusegrense": grense,
                        **ekstra})


def _eksempel() -> tuple[list[dict], dict]:
    """115 uker fra uke 1, 2012: 30 i drift, 3 over grensa med behandling,
    12 brakklagt og 70 i drift. Behandling fylles til uke 1, 2013."""
    rader = _uker(_med_tall(30, behandling="nei"),
                  _med_tall(3, "0.9", lus="over", behandling="ja"),
                  (12, "brakk", {"behandling": "nei"}), _med_tall(70))
    return rader, nettsted.syklusstripe(
        rader, _data(rader, behandling=("2012-01-02", "2012-12-31")))


def _stripeside(**kw) -> str:
    """Lokalitetssiden med eksempelets stripe og den lange grafen på
    stripas akse."""
    rader, stripe = _eksempel()
    serie = [dict(_uke_raa(), dato=r["mandag"], voksne_hunnlus=r["lus__voksne_hunnlus"],
                  lusegrense=r["sjo__lusegrense"]) for r in rader
             if r["lus__voksne_hunnlus"]]
    return _side(lus_serie=serie, lus=nettsted.til_visning(serie[-52:]),
                 lus_siste_uke=rader[-1]["mandag"],
                 lusegraf=nettsted.lusegraf(serie, (stripe["fra"], stripe["uker"])),
                 stripe=stripe, **kw)


def test_stripa_tegner_det_tidsaksen_sier_og_ikke_mer():
    """Hver verdi i tidsaksen har ett tegn og ett ord, og kildens «nei» er
    et tomt felt: talt og under grensa, ingen behandling."""
    rader = _uker((3, "fisk", {"behandling": "nei"}),
                  (2, "fisk", {"lus": "over", "behandling": "ja"}),
                  (1, "fisk", {"lus": "ikke_talt", "behandling": "nei"}),
                  (4, "brakk", {"behandling": "nei"}),
                  (2, "fisk", {"behandling": "nei"}))
    s = _stripe(rader)
    assert s["vises"] and s["felt"] == ["lus", "grunn", "behandling"]
    assert (s["fra"], s["til"], s["uker"]) == (START, "2012-03-19", 12)
    assert [(l["fra"], l["til"], l["tegn"], l["ord"]) for l in s["lop"]["grunn"]] == [
        ("2012-01-02", "2012-02-06", "drift", "i drift"),
        ("2012-02-13", "2012-03-05", "brakk", "brakklagt"),
        ("2012-03-12", "2012-03-19", "drift", "i drift")]
    assert [(l["fra"], l["til"], l["tegn"], l["ord"]) for l in s["lop"]["lus"]] == [
        ("2012-01-23", "2012-01-30", "over", "lus over grensa"),
        ("2012-02-06", "2012-02-06", "skravur", "lus ikke talt")]
    assert [(l["fra"], l["til"], l["tegn"]) for l in s["lop"]["behandling"]] == [
        ("2012-01-23", "2012-01-30", "behandling")]
    assert (s["fisk"], s["brakk"], s["utenfor"], s["ukjent"]) == (8, 4, 0, 0)


def test_fisk_i_stripa_er_tidsaksens_grunn_og_aldri_har_laksefisk():
    """16c 1a (M25): «i drift» er `stripe__grunn == fisk`, altså ikke
    brakklagt innenfor lusetellingen. Et anlegg BarentsWatch fører som
    lakselokalitet, men utenfor tellingen, er skravert, ikke i drift, og
    stripelaget bærer ikke `har_laksefisk` i det hele tatt."""
    assert not [k for k in tidsakse.STRIPEKOLONNER if "laksefisk" in k]
    rader = _uker((2, "utenfor", {"lus__har_laksefisk": "True"}), (3, "fisk"))
    s = _stripe(rader)
    assert [(l["tegn"], l["ord"]) for l in s["lop"]["grunn"]] == [
        ("skravur", "utenfor lusetellingen"), ("drift", "i drift")]


def test_hull_og_utenfor_er_skravur_og_aldri_brakk():
    """16c 1d: en uke lokaliteten mangler i hos kilden, en uke utenfor
    tellingen og kantukene er hull. Ordet sier hvilket slag."""
    rader = _uker((2, "ukjent", {"grunn_ukjent": "klarert_ikke_i_kilden"}),
                  (3, "fisk"),
                  (2, "ukjent", {"grunn_ukjent": "hull"}),
                  (2, "utenfor"),
                  (1, "ukjent", {"grunn_ukjent": "i_registeret_borte_fra_kilden"}))
    s = _stripe(rader)
    assert [(l["tegn"], l["ord"]) for l in s["lop"]["grunn"]] == [
        ("skravur", "klarert, ikke hos BarentsWatch"), ("drift", "i drift"),
        ("skravur", "mangler hos kilden"), ("skravur", "utenfor lusetellingen"),
        ("skravur", "i registeret, ikke hos BarentsWatch")]
    assert "brakk" not in s["tegn"]
    assert (s["utenfor"], s["ukjent"]) == (2, 5)
    # Tegnet som én sti på smal skjerm, uansett slag.
    assert [x["tegn"] for x in s["smal"]["stier"]].count("skravur") == 1


def test_en_verdi_stripa_ikke_kjenner_stopper_siden():
    """Kartet over tegn er eksakt. En ny verdi i tidsaksen tegnes ikke som
    et tomt felt: den stopper, så noen bestemmer hva den betyr."""
    rader = _uker((2, "fisk", {"lus": "noe_nytt"}))
    with pytest.raises(ValueError, match="noe_nytt"):
        _stripe(rader)
    with pytest.raises(ValueError, match="én per uke"):
        _stripe(_uker((2, "fisk")) + _uker((1, "fisk"), start="2012-02-06"))


def test_bare_skravur_er_ingen_stripe():
    """En lokalitet utenfor lusetellingen i hver uke (Hendneset, Dirdal)
    har tall om spennet og ingen figur."""
    s = _stripe(_uker((10, "utenfor")))
    assert s == {"vises": False, "fra": START, "til": "2012-03-05", "uker": 10,
                 "fisk": 0, "brakk": 0, "utenfor": 10, "ukjent": 0}
    assert nettsted.syklusstripe(None, _data(_uker((1, "fisk")))) is None
    assert nettsted.syklusstripe(_uker((1, "fisk")), None) is None


def test_behandling_tegnes_ikke_etter_at_kilden_sluttet_aa_fylle_feltet():
    """16c 1b: etter `dodt_fra` er cellen tom i tidsaksen, ikke «nei», og
    stripa har ingen behandling der. Linja under feltet går så langt
    kilden fyller det, og forklaringen sier uka."""
    rader = _uker((4, "fisk", {"behandling": "ja"}), (4, "fisk"),
                  start="2023-12-04")
    s = _stripe(rader)
    assert [(l["fra"], l["til"]) for l in s["lop"]["behandling"]] == [
        ("2023-12-04", "2023-12-25")]
    assert s["behandling_til"] == "2023-12-25"
    # Bred: linja slutter der uke 52/2023 slutter, fire av åtte uker inn.
    x = nettsted._ukeakse(8)
    assert s["bred"]["linjer"].startswith(f"M{nettsted._g(x(0))} ")
    assert s["bred"]["linjer"].endswith(f"H{nettsted._g(x(4))}")
    # Smal: bare 2023-raden har linje, og den er fire uker lang.
    assert s["smal"]["linjer"].count("M") == 1 and s["smal"]["linjer"].endswith("h24")
    beh = next(f for f in s["forklaring"] if f["felt"] == "behandling")
    assert "til uke 52, 2023" in beh["tekst"]
    assert beh["herkomst"] == {"kilde": "lusetall", "kort": "BarentsWatch",
                               "gjelder": "2023-12-25", "vist": "uke 52, 2023"}


def test_forklaringen_har_kilde_og_dato_for_hvert_felt():
    """16c 1e. Kilden er den som oppgir feltet, og datoen den siste uka
    feltet har en verdi. Drift er kildens vurdering, og teksten sier hva
    den bygger på: ingen luserapport på fire uker eller mer (R1c)."""
    s = _stripe(_uker((6, "fisk")))
    f = {x["felt"]: x for x in s["forklaring"]}
    assert list(f) == ["lus", "grunn", "behandling"]
    assert f["grunn"]["nivaa"] == "vurdert"
    assert f["grunn"]["tekst"] == ("Brakklagt er BarentsWatchs vurdering: anlegget "
                                   "har ikke rapportert lus på fire uker eller mer.")
    assert f["grunn"]["mer"] == ["I drift er de andre ukene i tellingen."]
    assert all(len(linje) <= publiseringsvakt.AVSNITTSGRENSE
               for x in s["forklaring"] for linje in x.get("mer", []))
    assert f["grunn"]["herkomst"]["gjelder"] == f["lus"]["herkomst"]["gjelder"] == "2012-02-06"
    assert f["lus"]["herkomst"]["kilde"] == "sjotemperatur"
    assert all(len(x["tekst"]) <= publiseringsvakt.AVSNITTSGRENSE for x in s["forklaring"])
    assert s["herkomst"]["vist"] == "uke 6, 2012" and s["herkomst"]["kort"] == "BarentsWatch"


def test_sykdom_er_tegnet_ferdig_men_vises_ikke():
    """Sykdomsfeltet står i tidsaksen, og 16c ber om det. Det vises ikke
    før forbudet mot ILA og PD på nettstedet er løftet
    (`nettsted.IKKE_PUBLISERTE_FELT`, `publiseringsvakt.sykdomsflagg()`).

    Prøven holder begge halvdeler: standardstripa har ikke feltet og
    siden har ikke ordene, og med feltet slått på har den dem, og vakten
    feller siden. Bryteren er `STRIPE_VIST`, ikke en vei rundt vakten.
    """
    assert "sykdom" in nettsted.STRIPEFELT and "sykdom" not in nettsted.STRIPE_VIST
    rader = _uker((3, "fisk", {"sykdom": "ingen", "sykdom__ila": "ingen aktiv sak",
                               "sykdom__pd": "ingen aktiv sak"}),
                  (2, "fisk", {"sykdom": "aktiv", "sykdom__ila": "ingen aktiv sak",
                               "sykdom__pd": "påvist"}),
                  (1, "brakk", {"sykdom": "aktiv", "sykdom__ila": "mistanke",
                                "sykdom__pd": "påvist"}),
                  start="2026-01-05")
    data = nettsted.Stripedata({}, siste_uke=rader[-1]["mandag"], behandling=None,
                               sykdom_fra="2024-11-25", sykdom_hentet="2026-11-04")
    uten = nettsted.syklusstripe(rader, data)
    assert "sykdom" not in uten["lop"] and "sykdom" not in uten["tegn"]
    side = _side(stripe=uten)
    assert not publiseringsvakt.sykdomsflagg(side, "lokalitet/31397/index.html")

    med = nettsted.syklusstripe(rader, data, vist=nettsted.STRIPEFELT)
    assert [(l["fra"], l["til"], l["ord"]) for l in med["lop"]["sykdom"]] == [
        ("2026-01-26", "2026-02-02", "PD påvist"),
        ("2026-02-09", "2026-02-09", "ILA mistanke og PD påvist")]
    syk = next(f for f in med["forklaring"] if f["felt"] == "sykdom")
    assert syk["herkomst"]["kort"] == "Mattilsynet"
    assert syk["herkomst"]["gjelder"] == "2026-11-04"
    funn = publiseringsvakt.sykdomsflagg(_side(stripe=med), "lokalitet/31397/index.html")
    assert [f.slag for f in funn] == ["sykdomsflagg"]


# ------------------------------------------------------------- tegningene


def test_den_smale_stripa_har_en_rad_per_aar_og_seks_enheter_per_uke():
    """16c tillegg 3: tegnet for 390 px. 40 enheter til årstallet og 53
    uker à 6 er 358, bredden på spalta på en telefon på 390."""
    assert nettsted.SMAL_ETIKETT + 53 * nettsted.SMAL_CELLE == nettsted.SMAL_BREDDE == 358
    # Uke 52/2012, så uke 1 og 2 i 2013: løpet brytes ved årsskiftet.
    rader = _uker((3, "fisk"), start="2012-12-24")
    sm = _stripe(rader)["smal"]
    assert [a["etikett"] for a in sm["aar"]] == ["2012", "2013"]
    drift = next(x["d"] for x in sm["stier"] if x["tegn"] == "drift")
    plass, radhoyde = nettsted._feltplasser(nettsted.STRIPE_VIST, nettsted.SMAL_FELT,
                                           nettsted.SMAL_LUFT)
    stigning = radhoyde + nettsted.SMAL_RADLUFT
    y = plass["grunn"]
    assert drift == (nettsted._rekt(40 + 51 * 6, y, 6, 7)
                     + nettsted._rekt(40, y + stigning, 12, 7))
    assert sm["bredde"] == 358 and sm["hoyde"] == nettsted._rund(2 * stigning - 5)
    # ISO-uke 53 (2015) står i siste celle og går ikke utenfor tegneflata.
    u53 = _stripe(_uker((1, "fisk"), start="2015-12-28"))["smal"]
    assert next(x["d"] for x in u53["stier"]).startswith(f"M{40 + 52 * 6} ")


def test_hvert_tegn_har_sin_egen_form_uten_farge():
    """16c 1e: feltene kan leses uten farge. I en uke med alt: lus over
    grensa er en strek OVER båndet, behandling er prikker UNDER det (én
    per uke, halv bredde), brakklagt er en ring og ikke en flate, og
    skravuren har sin egen sti."""
    rader = _uker((2, "fisk", {"lus": "over", "behandling": "ja"}),
                  (2, "brakk", {"behandling": "nei"}),
                  (2, "fisk", {"lus": "ikke_talt"}))
    sm = _stripe(rader)["smal"]
    d = {x["tegn"]: x["d"] for x in sm["stier"]}
    plass, _ = nettsted._feltplasser(nettsted.STRIPE_VIST, nettsted.SMAL_FELT,
                                     nettsted.SMAL_LUFT)
    assert set(d) == {"over", "drift", "brakk", "behandling", "skravur"}
    assert d["over"] == nettsted._rekt(40, plass["lus"], 12, 3)
    assert plass["lus"] + 3 <= plass["grunn"] < plass["grunn"] + 7 <= plass["behandling"]
    # To prikker à tre enheter, med luft mellom: ikke én strek på tolv.
    assert d["behandling"] == (nettsted._rekt(41.5, plass["behandling"], 3, 3)
                               + nettsted._rekt(47.5, plass["behandling"], 3, 3))
    # Ringen ligger en halv enhet innenfor ukene den gjelder.
    assert d["brakk"] == nettsted._rekt(52.5, plass["grunn"] + 0.5, 11, 6)
    css = (nettsted.MALER / "stil.css").read_text(encoding="utf-8")
    assert re.search(r"\.ss-brakk\s*\{\s*fill:\s*none;\s*stroke:\s*var\(--ink-dempet\)", css)
    side = _side(stripe=_stripe(rader))
    assert re.search(r'<path class="ss-skravur" fill="url\(#ss-skr-s\)"', side)
    assert '<pattern id="ss-skr-s"' in side and '<pattern id="ss-skr-b"' in side


def test_stripa_og_grafen_staar_paa_samme_akse():
    """16c tillegg 3: på bred skjerm står stripa på lusegrafens x-akse, så
    en periode står rett over søylene for de samme ukene. Aksen er
    stripas spenn, også når lusetallene begynner senere."""
    rader = _uker((4, "ukjent", {"grunn_ukjent": "klarert_ikke_i_kilden"}),
                  (6, "fisk"), (5, "brakk"), (10, "fisk"))
    s = _stripe(rader)
    serie = [dict(_uke_raa(), dato=r["mandag"], voksne_hunnlus="0.3", lusegrense="0.5")
             for r in rader if r["stripe__grunn"] == "fisk"]
    g = nettsted.lusegraf(serie, (s["fra"], s["uker"]))
    assert (g["bredde"], g["ukeplasser"], g["mangler"]) == (s["bred"]["bredde"], 25, 5)
    x = nettsted._ukeakse(25)
    assert [b["x"] for b in g["soyler"]] == [x(i) for i in (4, 5, 6, 7, 8, 9)
                                              + tuple(range(15, 25))]
    grunn = {gr["tegn"]: gr for gr in s["bred"]["grupper"] if gr["felt"] == "grunn"}
    assert [l["x"] for l in grunn["drift"]["lop"]] == [x(4), x(15)]
    assert grunn["drift"]["lop"][0]["b"] == round(x(10) - x(4), 1)
    assert grunn["drift"]["lop"][0]["tittel"] == "uke 5–10, 2012: i drift"
    # Ringen står en halv enhet inn, på de samme ukene.
    assert grunn["brakk"]["lop"][0]["x"] == round(x(10) + 0.5, 1)
    assert grunn["skravur"]["lop"][0]["tittel"] == (
        "uke 1–4, 2012: klarert, ikke hos BarentsWatch")


def test_tekstversjonen_er_de_samme_lopene_aar_for_aar():
    """16c 1f: periodene som tekst, per år, av de samme løpene som
    tegningene. Grunnen kronologisk, de andre feltene med ordet først."""
    rader = _uker((3, "fisk"), (2, "fisk", {"lus": "over", "behandling": "ja"}),
                  (4, "brakk"), (2, "fisk", {"lus": "ikke_talt"}),
                  start="2012-12-03")
    tekst = _stripe(rader)["tekst"]
    assert tekst == [
        {"aar": "2012", "linjer": ["uke 49–52 i drift", "lus over grensa uke 52",
                                   "behandling uke 52"]},
        {"aar": "2013", "linjer": ["uke 1 i drift, uke 2–5 brakklagt, uke 6–7 i drift",
                                   "lus over grensa uke 1", "lus ikke talt uke 6–7",
                                   "behandling uke 1"]}]


def test_ingen_linje_i_tekstversjonen_er_over_avsnittsgrensa():
    """Verste fall: behandling annenhver uke i et helt år, 26 enkeltuker.
    Linja brekkes og sier at den fortsetter."""
    strekk = []
    for _ in range(26):
        strekk += [(1, "fisk", {"behandling": "ja"}), (1, "fisk", {"behandling": "nei"})]
    tekst = _stripe(_uker(*strekk))["tekst"]
    linjer = tekst[0]["linjer"]
    assert max(len(l) for l in linjer) <= publiseringsvakt.AVSNITTSGRENSE
    beh = [l for l in linjer if l.startswith("behandling")]
    assert len(beh) == 2 and beh[1].startswith("behandling, fortsatt: uke ")
    uker = re.findall(r"\b\d+\b", " ".join(beh))
    assert uker == [str(u) for u in range(1, 53, 2)]


# --------------------------------------------------------------- på siden


def test_siden_har_stripa_i_to_tegninger_over_grafen():
    """Smal og bred tegning av stripa står begge i markupen, foran grafen,
    og beholderen `.syklus` velger etter sin egen bredde (stilarket)."""
    side = _stripeside()
    assert "<h2 id=\"lus-tittel\">Drift og lakselus, uke for uke</h2>" in side
    syklus = re.search(r'<div class="syklus">(.*?)</div>\s*<details class="tallboks stripe-om">',
                       side, re.S).group(1)
    assert len(re.findall(r'<svg class="syklusstripe kun-smal"', syklus)) == 1
    assert len(re.findall(r'<svg class="syklusstripe kun-bred"', syklus)) == 1
    assert len(re.findall(r'<svg class="lusegraf"', syklus)) == 1
    # Rekkefølgen er den en telefon får: stripa, så grafen.
    assert (syklus.index("syklusstripe kun-smal") < syklus.index("syklusstripe kun-bred")
            < syklus.index('class="lusegraf"'))
    css = (nettsted.MALER / "stil.css").read_text(encoding="utf-8")
    assert ".syklus { container-type: inline-size; }" in css
    assert re.search(r"@container \(min-width: 45rem\) \{\s*\.syklus \.kun-bred \{ display: block; \}"
                     r"\s*\.syklus \.kun-smal \{ display: none; \}", css)
    # Stripa står etter tilstanden og i hovedspalta, ikke i den klebrige
    # (16c, tillegg 4).
    assert side.index('class="lok-tilstand"') < side.index('class="lok-tidslinje"') \
        < side.index('class="syklus"')
    tilstand = side[side.index('class="lok-tilstand"'):side.index('class="lok-tidslinje"')]
    assert "syklus" not in tilstand


def test_uten_stripe_staar_den_lange_grafen_paa_alle_bredder():
    """En side tidsaksen ikke har (eller en `lok` laget for hånd) er som
    før: én graf, på alle bredder, under den gamle overskriften."""
    serie = [dict(_uke_raa(), voksne_hunnlus="0.3")]
    side = _side(lus_serie=serie, lusegraf=nettsted.lusegraf(serie))
    assert '<h2 id="lus-tittel">Lakselus, voksne hunnlus per fisk</h2>' in side
    assert '<figure class="graf">' in side and "kun-bred" not in side
    assert "syklusstripe" not in side and "Uker i drift" not in side


def test_stripas_tekst_paa_siden_har_uker_og_ingen_iso_datoer():
    """16c tillegg 7: «uke N, åååå» ved stripa, ISO bare i attributter."""
    side = _stripeside()
    lusedel = re.search(r'<section[^>]*id="lakselus".*?</section>', side, re.S).group(0)
    synlig = " ".join(re.sub(r"<[^>]+>", " ", lusedel).split())
    assert not re.findall(r"(?<![\d-])\d{4}-\d{2}-\d{2}(?![\d-])", synlig)
    assert "uke 31–33, 2012: lus over grensa" in synlig        # tips i den brede stripa
    assert "Fra uke 1, 2012 til uke 11, 2014." in synlig
    assert 'data-fra="2012-01-02" data-uker="115"' in lusedel


def test_siden_med_stripe_har_ingen_funn_i_porten():
    """Avsnittsgrensa, påstandene og attribusjonen: stripa viser
    sjøtemperaturkildens grense, og da er den en av sidens kilder."""
    _rader, stripe = _eksempel()
    assert "sjotemperatur" in nettsted.lokalitetskilder(
        {"stripe": stripe, "paastander": {}, "bevis": []})
    assert "sjotemperatur" not in nettsted.lokalitetskilder(
        {"stripe": {"vises": False}, "paastander": {}, "bevis": []})
    side = _stripeside()
    funn = publiseringsvakt.sidefunn("lokalitet/31397/index.html", side)
    assert not funn, [str(f) for f in funn]
    assert not publiseringsvakt.raa_tidsstempler(side, "x")
    assert not publiseringsvakt.sykdomsflagg(side, "x")


# ------------------------------------------------------------ uker i drift


def test_uker_i_drift_er_lopet_som_ender_i_siste_uke():
    """16c punkt 2: ukene siden siste brakklegging, talt i stripa, med
    uka løpet begynner og uka det gjelder til."""
    rader = _uker((5, "fisk"), (3, "brakk"), (7, "fisk"))
    d = _stripe(rader)["drift"]
    assert d == {"tilstand": "drift", "uker": 7, "lop_uker": 7,
                 "fra": "2012-02-27", "til": "2012-04-09", "fra_seriestart": False}


def test_uker_i_drift_er_null_naar_siste_uke_er_brakklagt():
    d = _stripe(_uker((5, "fisk"), (3, "brakk")))["drift"]
    assert (d["tilstand"], d["uker"], d["lop_uker"], d["fra"]) == (
        "brakk", 0, 3, "2012-02-06")


@pytest.mark.parametrize("slutt", [
    (2, "ukjent", {"grunn_ukjent": "hull"}),
    (2, "utenfor"),
])
def test_uker_i_drift_paastaas_ikke_naar_siste_uke_er_et_hull(slutt):
    """Et hull og en uke utenfor tellingen avslutter løpet, som i
    produksjonsperiodene. Da er det ingen påstand å gjøre."""
    assert _stripe(_uker((5, "fisk"), slutt))["drift"] is None


def test_uker_i_drift_paastaas_ikke_naar_stripa_slutter_foer_siste_uke():
    rader = _uker((5, "fisk"))
    assert _stripe(rader, siste="2012-03-05")["drift"] is None


def test_uker_i_drift_sier_fra_naar_lopet_begynner_der_serien_begynner():
    """Har lokaliteten vært i drift siden første uke på tidsaksen, kan
    løpet ha vart lenger enn tallet sier."""
    assert _stripe(_uker((4, "fisk")))["drift"]["fra_seriestart"] is True
    senere = _uker((4, "fisk"), start="2020-01-06")
    assert _stripe(senere)["drift"]["fra_seriestart"] is False


def test_uker_i_drift_staar_ved_stripa_med_kilde_og_dato():
    """16c punkt 2: tallet, uka løpet begynner, og kilden med uka det
    gjelder til. Merket som en påstand porten kan lese."""
    side = _stripeside()
    blokk = re.search(r'<dl class="fakta fakta--tett" aria-label="Drift"(.*?)</dl>',
                      side, re.S).group(1)
    # 115 uker fra uke 1, 2012: siste uke er uke 11, 2014, og det siste
    # løpet i drift er de 70 siste, fra uke 46, 2012.
    assert 'data-kilde="lusetall" data-gjelder="2014-03-10" data-nivaa="regnet"' in blokk
    assert re.search(r'<dt>Uker i drift</dt>\s*<dd><span data-felt="uker_i_drift">70</span>',
                     blokk)
    flat = " ".join(re.sub(r"<[^>]+>", " ", blokk).split())
    assert "70 siden uke 46, 2012 BarentsWatch · uke 11, 2014" in flat
    assert '<time datetime="2014-03-10">uke 11, 2014</time>' in blokk
    # Tallet står ved stripa: etter overskriften, foran tegningene.
    assert side.index('id="lus-tittel"') < side.index('aria-label="Drift"') \
        < side.index('class="syklus"')
    funn = publiseringsvakt.sidefunn("lokalitet/31397/index.html", side)
    assert not funn, [str(f) for f in funn]


def test_uten_paastand_om_drift_staar_ikke_tallet():
    """Slutter stripa i et hull, har siden stripa og ikke tallet."""
    rader = _uker(_med_tall(20), (3, "ukjent", {"grunn_ukjent": "hull"}))
    side = _side(stripe=_stripe(rader))
    assert "syklusstripe kun-smal" in side and "Uker i drift" not in side


# --------------------------------------------------- den korte grafen (3)


def test_den_korte_grafen_er_de_siste_104_ukene_paa_en_tegneflate_for_390():
    """16c punkt 3 og tillegg 1: lus mot grensa, siste 104 uker, grensa som
    linje, fra tidsaksen. Én enhet er én piksel på 390."""
    rader = _uker(_med_tall(60), _med_tall(100, "0.7", lus="over"))
    data = _data(rader)
    g = nettsted.kortgraf(rader, data)
    assert (g["bredde"], g["hoyde"], g["vindu_uker"]) == (358, 150, 104)
    assert nettsted.KORTGRAF_BREDDE == nettsted.SMAL_BREDDE, "samme tegneflate som stripa"
    assert g["vindu_til"] == rader[-1]["mandag"] and g["vindu_fra"] == rader[-104]["mandag"]
    assert (g["uker"], g["ukeplasser"], g["uker_med_tall"]) == (104, 104, 104)
    # 4 uker under grensa og 100 over: samme regel som den lange grafen.
    assert g["over"] == 100 and [b["over"] for b in g["soyler"][:5]] == [False] * 4 + [True]
    # Grenselinja begynner ved plottets venstre kant, 40 enheter inn: der
    # stripas uker begynner, rett over.
    assert g["grense"]["verdier"] == "0,5"
    assert g["plott_x"] == nettsted.SMAL_ETIKETT == 40
    assert re.match(r"M40(\.0)? ", g["grense"]["d"])
    assert g["soyler"][0]["uke"] == visningsord.uke(g["vindu_fra"])


def test_den_korte_grafen_har_tomrom_for_uker_uten_tall_og_for_hull():
    rader = _uker(_med_tall(100), (2, "ukjent", {"grunn_ukjent": "hull"}),
                  (3, "brakk"), _med_tall(5))
    g = nettsted.kortgraf(rader, _data(rader))
    # 104 uker i vinduet: 2 mangler hos kilden, 3 brakklagte uten tall.
    assert (g["uker"], g["mangler"], g["uten_tall"], g["uker_med_tall"]) == (102, 2, 3, 99)
    assert len(g["soyler"]) == 99
    assert (g["hull_forklart"], g["hull_utenfor"], g["hull_uforklart"]) == (3, 0, 0)


def test_den_korte_grafen_teller_uker_utenfor_tellingen_for_seg():
    """Tidsaksens «utenfor» er ikke brakklegging (16c, tillegg 6)."""
    rader = _uker(_med_tall(90), (4, "utenfor"), (3, "brakk"), _med_tall(7))
    g = nettsted.kortgraf(rader, _data(rader))
    assert (g["uten_tall"], g["hull_forklart"], g["hull_utenfor"],
            g["hull_uforklart"]) == (7, 3, 4, 0)


def test_et_aarstall_som_ikke_faar_plass_under_den_korte_grafen_staar_ikke():
    """Årstallet er midtstilt på årsskiftet. De første ukene i et nytt år
    står skiftet ved høyre kant, og etiketten ville stått inntil 10,9
    enheter utenfor tegneflata og blitt klipt. Den står fra uka den får
    plass: fire uker etter skiftet."""
    def aarstall(uker: int) -> list[str]:
        rader = _uker(_med_tall(uker))
        g = nettsted.kortgraf(rader, _data(rader))
        for a in g["aar"]:
            assert nettsted.KORTGRAF_AARSTALL / 2 <= a["x"] \
                <= g["bredde"] - nettsted.KORTGRAF_AARSTALL / 2, a
        return [a["etikett"] for a in g["aar"]]

    # 156 uker fra uke 1, 2012 slutter i uke 52, 2014. Uke 1, 2015 er nr. 157.
    assert aarstall(156) == ["2014"]
    assert aarstall(157) == ["2014"], "skiftet til 2015 i siste uke: ingen plass"
    assert aarstall(160) == ["2014"], "tre uker etter skiftet: fortsatt ikke"
    assert aarstall(161) == ["2014", "2015"], "fire uker etter: plass"
    # Den lange grafen er urørt: årstallet står også i uka for skiftet.
    serie = [dict(_uke_raa(), dato=r["mandag"], voksne_hunnlus="0.3")
             for r in _uker(_med_tall(157))]
    assert [a["etikett"] for a in nettsted.lusegraf(serie)["aar"]] == ["2013", "2014", "2015"]


def test_uten_ett_tall_i_vinduet_er_det_ingen_kort_graf():
    """En akse uten en eneste verdi er en ramme uten innhold. Siden sier
    da at de siste 104 ukene ikke har lusetall."""
    rader = _uker(_med_tall(20), (110, "brakk"))
    assert nettsted.kortgraf(rader, _data(rader)) is None
    assert nettsted.kortgraf(None, _data(rader)) is None
    serie = [dict(_uke_raa(), dato=r["mandag"], voksne_hunnlus="0.3")
             for r in rader[:20]]
    side = _side(lus_serie=serie, lusegraf=nettsted.lusegraf(serie),
                 stripe=_stripe(rader), kortgraf=None)
    assert '<p class="tomt kun-smal">Ingen lusetall i de siste 104 ukene.</p>' in side
    assert '<figure class="graf kun-bred">' in side


def _kort_side() -> str:
    rader, _stripe_ = _eksempel()
    data = _data(rader, behandling=("2012-01-02", "2012-12-31"))
    return _stripeside(kortgraf=nettsted.kortgraf(rader, data))


def test_den_korte_grafen_staar_paa_siden_for_smal_skjerm():
    """Den korte grafen vises på smal skjerm og den lange på bred: begge
    står i markupen, og beholderen `.syklus` velger. Rekkefølgen er den en
    telefon får: stripa, den korte grafen, den lange."""
    side = _kort_side()
    syklus = re.search(r'<div class="syklus">(.*?)</div>\s*<details class="tallboks stripe-om">',
                       side, re.S).group(1)
    assert len(re.findall(r'<figure class="graf kun-smal">\s*<svg class="lusegraf lusegraf--kort"',
                          syklus)) == 1
    assert len(re.findall(r'<figure class="graf kun-bred">\s*<svg class="lusegraf"', syklus)) == 1
    assert (syklus.index("syklusstripe kun-smal") < syklus.index("lusegraf--kort")
            < syklus.index('<figure class="graf kun-bred">'))
    # Hver graf har sin egen tittel og beskrivelse: to like id-er er én for mye.
    for id_ in ("lusegraf-tittel", "lusegraf-tekst", "kortgraf-tittel", "kortgraf-tekst"):
        assert side.count(f'id="{id_}"') == 1, id_
    flat = " ".join(re.sub(r"<[^>]+>", " ", syklus).split())
    assert "Voksne hunnlus per fisk, de siste 104 ukene" in flat
    # Vinduet er 104 uker til og med siste uke: uke 12, 2012 til uke 11, 2014.
    assert "Én søyle per uke fra uke 12, 2012 til uke 11, 2014" in flat
    # ETIKETTENE ER MINST 12 PX NED TIL 360. Tegningene er 358 enheter og
    # krymper med spalta: 328 px på 360 (360 minus 16 px marg på hver side).
    css = (nettsted.MALER / "stil.css").read_text(encoding="utf-8")
    for regel in (r"\.lusegraf--kort \.akse text \{ font-size: ([\d.]+)px; \}",
                  r"\.ss-aar \{ font-size: ([\d.]+)px;"):
        enheter = float(re.search(regel, css).group(1))
        assert enheter * 328 / nettsted.SMAL_BREDDE >= 12, (regel, enheter)
    funn = publiseringsvakt.sidefunn("lokalitet/31397/index.html", side)
    assert not funn, [str(f) for f in funn]


def test_den_korte_grafen_teller_som_kilde_for_grensa():
    """Grensa i den korte grafen er sjøtemperaturkildens, som i den lange."""
    rader, _stripe_ = _eksempel()
    kort = nettsted.kortgraf(rader, _data(rader))
    assert kort["grense"] and "sjotemperatur" in nettsted.lokalitetskilder(
        {"kortgraf": kort, "paastander": {}, "bevis": []})


# ============================================ stripa på portens bygg (5)
#
# TEGNINGENE LESES TILBAKE TIL UKER. Den brede stripa har aksen i
# `data-fra` og `data-uker`, og hvert løp er en `<rect>` med x og bredde på
# lusegrafens akse. Den smale har én sti per tegn, og hver delsti er et
# løp i en årsrad. Begge leses her uten nettsted.py sine tegnefunksjoner,
# og holdes mot tidsaksen med en tabell som står HER: prøven skal ikke
# kunne bli grønn av at koden den prøver, tar feil to steder.

import random                # noqa: E402

BRED_SVG = re.compile(
    r'<svg class="syklusstripe kun-bred"[^>]*data-fra="([\d-]+)" data-uker="(\d+)"'
    r'[^>]*>(.*?)</svg>', re.S)
SMAL_SVG = re.compile(r'<svg class="syklusstripe kun-smal"[^>]*>(.*?)</svg>', re.S)
GRUPPE = re.compile(r'<g class="ss-(\w+)" data-stripefelt="(\w+)"[^>]*>(.*?)</g>', re.S)
REKT = re.compile(r'<rect x="([\d.]+)" y="[\d.]+" width="([\d.]+)" height="[\d.]+">'
                  r'<title>([^<]*)</title></rect>')
STI = re.compile(r'<path class="ss-(\w+)"[^>]*\bd="([^"]*)"')
DELSTI = re.compile(r"M([\d.]+) ([\d.]+)h([\d.]+)v([\d.]+)h-[\d.]+z")

# Tidsaksens verdi -> tegnet på siden. Skrevet for seg, ikke importert.
VENTET_TEGN = {
    "grunn": {"fisk": "drift", "brakk": "brakk", "utenfor": "skravur",
              "ukjent": "skravur"},
    "lus": {"over": "over", "ikke_talt": "skravur"},
    "behandling": {"ja": "behandling", "ukjent": "skravur"},
}
FELT = ("lus", "grunn", "behandling")


def _mandag(start: str, i: int) -> str:
    return (dt.date.fromisoformat(start) + dt.timedelta(weeks=i)).isoformat()


def _les_bred(side: str) -> dict[str, dict[str, str]] | None:
    """{felt: {mandag: tegn}} lest av den brede tegningen, eller None."""
    m = BRED_SVG.search(side)
    if not m:
        return None
    start, n, kropp = m.group(1), int(m.group(2)), m.group(3)
    v, h = nettsted.GRAF_MARG["v"], nettsted.GRAF_MARG["h"]
    steg = (nettsted.GRAF_BREDDE - v - h) / n
    ut: dict[str, dict[str, str]] = {f: {} for f in FELT}
    for tegn, felt, innhold in GRUPPE.findall(kropp):
        for x, b, _tittel in REKT.findall(innhold):
            x, b = float(x), float(b)
            if tegn == "brakk":             # ringen står en halv enhet inn
                x, b = x - 0.5, b + 1
            i0 = round((x - v) / steg)
            for i in range(i0, i0 + max(1, round(b / steg))):
                uke = _mandag(start, i)
                assert uke not in ut[felt], f"to tegn i samme uke: {felt} {uke}"
                ut[felt][uke] = tegn
    return ut


def _les_smal(side: str) -> dict[str, dict[str, str]] | None:
    """Det samme lest av den smale tegningen: rad er år, kolonne er uke."""
    m = SMAL_SVG.search(side)
    if not m:
        return None
    kropp = m.group(1)
    aar0 = int(re.search(r'<text class="ss-aar"[^>]*>(\d{4})</text>', kropp).group(1))
    plass, radhoyde = nettsted._feltplasser(FELT, nettsted.SMAL_FELT, nettsted.SMAL_LUFT)
    stigning = radhoyde + nettsted.SMAL_RADLUFT
    ut: dict[str, dict[str, str]] = {f: {} for f in FELT}
    for tegn, d in STI.findall(kropp):
        if tegn == "linje":
            continue
        for x, y, b, _h in DELSTI.findall(d):
            x, y, b = float(x), float(y), float(b)
            if tegn == "brakk":
                x, y, b = x - 0.5, y - 0.5, b + 1
            elif tegn == "behandling":      # én prikk per uke, midt i cella
                x, b = x - 1.5, nettsted.SMAL_CELLE
            rad = int(y // stigning)
            felt = min(FELT, key=lambda f: abs(plass[f] - (y - rad * stigning)))
            kol = round((x - nettsted.SMAL_ETIKETT) / nettsted.SMAL_CELLE)
            for k in range(kol, kol + round(b / nettsted.SMAL_CELLE)):
                uke = dt.date.fromisocalendar(aar0 + rad, k + 1, 1).isoformat()
                assert uke not in ut[felt], f"to tegn i samme uke: {felt} {uke}"
                ut[felt][uke] = tegn
    return ut


def _ventet(rader: list[dict]) -> dict[str, dict[str, str]]:
    """{felt: {mandag: tegn}} slik tidsaksen sier det, for de tre feltene."""
    ut: dict[str, dict[str, str]] = {f: {} for f in FELT}
    for r in rader:
        for felt in FELT:
            tegn = VENTET_TEGN[felt].get(r[f"stripe__{felt}"])
            if tegn:
                ut[felt][r["mandag"]] = tegn
    return ut


@pytest.fixture(scope="module")
def per_lokalitet(stripelaget) -> dict[str, list[dict]]:
    return {str(k[0]): v.to_dicts() for k, v in stripelaget.tabell.partition_by(
        "lokalitet", as_dict=True, maintain_order=True).items()}


def _har_merke(ventet: dict) -> bool:
    return any(t != "skravur" for felt in ventet.values() for t in felt.values())


@trenger_bygg
def test_stripa_paa_siden_er_tidsaksens_celler(per_lokalitet):
    """Hver lokalitetsside: stripa står der når, og bare når, tidsaksen har
    noe å vise, og hver uke i hvert felt har tegnet tidsaksen sier, i begge
    tegningene.

    MÅLT 26.11.2026: 1 031 sider med minst én uke fisk eller brakk, og
    752 som er utenfor lusetellingen eller mangler i hver uke.
    """
    feil, med, uten = [], 0, 0
    for fil in _lokalitetssider():
        loknr = fil.parent.name
        side = fil.read_text(encoding="utf-8")
        ventet = _ventet(per_lokalitet.get(loknr, []))
        bred, smal = _les_bred(side), _les_smal(side)
        if not _har_merke(ventet):
            uten += 1
            if bred is not None or smal is not None or "syklusstripe" in side:
                feil.append((loknr, "stripe uten noe å vise"))
            continue
        med += 1
        for navn, lest in (("bred", bred), ("smal", smal)):
            if lest is None:
                feil.append((loknr, navn, "mangler"))
            elif lest != ventet:
                felt = next(f for f in FELT if lest[f] != ventet[f])
                ulike = sorted(set(lest[felt].items()) ^ set(ventet[felt].items()))
                feil.append((loknr, navn, felt, ulike[:3]))
    assert not feil, f"{len(feil)} funn: {feil[:5]}"
    assert med > 900 and uten > 500, (med, uten)


@trenger_bygg
def test_fem_tilfeldige_lokaliteter_og_uker_stemmer_med_tidsaksen(stripelaget,
                                                                  per_lokalitet):
    """Oppdragets prøve, ordrett: fem tilfeldige lokaliteter og uker på en
    bygget side mot tidsaksen. Utvalget trekkes med siste lusetalluke som
    frø, så det er nytt hver uke og det samme i to kjøringer av samme bygg.
    """
    rng = random.Random(stripelaget.siste_uke)
    kandidater = sorted(l for l, r in per_lokalitet.items() if _har_merke(_ventet(r))
                        and (NETTSTED / "lokalitet" / l / "index.html").exists())
    trukket = []
    for loknr in rng.sample(kandidater, 5):
        rader = per_lokalitet[loknr]
        rad = rng.choice(rader)
        side = (NETTSTED / "lokalitet" / loknr / "index.html").read_text("utf-8")
        bred, smal = _les_bred(side), _les_smal(side)
        for felt in FELT:
            ventet = VENTET_TEGN[felt].get(rad[f"stripe__{felt}"])
            sett = (bred[felt].get(rad["mandag"]), smal[felt].get(rad["mandag"]))
            assert sett == (ventet, ventet), (
                f"{loknr} {visningsord.uke(rad['mandag'])} {felt}: tidsaksen sier "
                f"{rad[f'stripe__{felt}']!r}, siden tegner {sett}")
        trukket.append((loknr, rad["mandag"]))
    assert len(trukket) == 5


@trenger_bygg
def test_ingen_behandlingscelle_etter_at_feltet_er_dodt(per_lokalitet):
    """Etter `kilder.lusetall.dodt_fra` fyller ikke kilden behandling. På
    siden har ingen uke fra den datoen et tegn i behandlingsfeltet, verken
    behandling eller skravur, i noen av tegningene eller i teksten."""
    import paastand
    dodt = paastand.dodt_fra("lusetall")["har_medikamentell_behandling"]
    funn, sett = [], 0
    for fil in _lokalitetssider():
        side = fil.read_text(encoding="utf-8")
        for navn, lest in (("bred", _les_bred(side)), ("smal", _les_smal(side))):
            if lest is None:
                continue
            sett += len(lest["behandling"])
            etter = sorted(u for u in lest["behandling"] if u >= dodt)
            if etter:
                funn.append((fil.parent.name, navn, etter[:3]))
        for aar, linjer in re.findall(r"<div><dt>(\d{4})</dt>(.*?)</div>", side, re.S):
            if int(aar) >= int(dodt[:4]) and "behandling" in linjer:
                funn.append((fil.parent.name, "tekst", aar))
    assert sett > 10_000, f"prøven har ikke sett behandling: {sett} uker"
    assert not funn, f"{len(funn)} funn: {funn[:5]}"


def _side_for(loknr: str) -> str:
    return (NETTSTED / "lokalitet" / loknr / "index.html").read_text(encoding="utf-8")


def _maanedsrad(side: str, maanedsslutt: str) -> str:
    tabell = MAANEDSTABELL.search(side)
    m = re.search(rf'<tr data-kilde="biomasselag" data-gjelder="{maanedsslutt}".*?</tr>',
                  tabell.group() if tabell else "", re.S)
    return " ".join(re.sub(r"<[^>]+>", " ", m.group()).split()) if m else ""


@trenger_bygg
def test_hendneset_viser_ingen_brakklegging_for_et_kveiteanlegg_paa_land(per_lokalitet):
    """Hendneset (10204), det ene eksemplet i «09» (gjengitt i
    havbruk-analyse analyse/a2-uenige-registre/REGLER.md): biomasselaget
    sa fisk, BarentsWatch «brakklagt». BarentsWatch teller ikke lus der
    (kveite, på land), så flagget er ingen påstand om fisken. Siden har
    ingen stripe, ingen «brakklagt» fra BarentsWatch og ingen lakselus i
    tilstanden, og sier at lusetellingen ikke gjelder anlegget."""
    rader = per_lokalitet["10204"]
    assert {r["stripe__grunn"] for r in rader} == {"utenfor"}
    side = _side_for("10204")
    assert "syklusstripe" not in side and "Uker i drift" not in side
    assert '<h2 id="lus-tittel">Lakselus, voksne hunnlus per fisk</h2>' in side
    flat = " ".join(re.sub(r"<[^>]+>", " ", side).split())
    assert f"Lusetellingen gjelder ikke anlegget i {len(rader)} av {len(rader)} uker" in flat
    assert 'data-felt="brakklagt"' not in side and "<dt>Lakselus</dt>" not in side
    assert "produksjonsperiode" not in side
    # Biomasselagets rapport står, med sin kilde og sin dato — og med
    # KILDENS SISTE ORD. Fiskeridirektoratet reviderte raden for
    # 31.12.2025: «Ja» i snapshotet 30.11.2026, «Nei» 07.12.2026 (Heine,
    # 08.12.2026: «Nei (før: Ja)» er riktig visning). Prøven sjekker at
    # revisjonen vises, ikke at den gamle verdien står.
    rad = _maanedsrad(side, "2025-12-31")
    assert rad.startswith("31.12.2025 Nei (før: Ja ) Fiskeridir. · 31.12.2025"), rad
    assert not rad.startswith("31.12.2025 Ja"), rad


@trenger_bygg
def test_hillersvik_viser_brakk_i_uke_40_selv_om_biomasselaget_sier_fisk(per_lokalitet):
    """Hillersvik (10300), det andre eksemplet i «09»: «Ja, Laks» per
    30.09.2026 mot «brakklagt» i uke 40. Stripa viser det kilden sa, uten
    å tolke: uke 40/2026 er brakklagt i begge tegningene, og raden for
    30.09 har begge påstandene, merket uenige. Ved 31.08 (uke 36) var de
    enige."""
    uker = {r["mandag"]: r["stripe__grunn"] for r in per_lokalitet["10300"]}
    assert (uker["2026-08-31"], uker["2026-09-28"]) == ("fisk", "brakk")
    side = _side_for("10300")
    for lest in (_les_bred(side), _les_smal(side)):
        assert (lest["grunn"]["2026-08-31"], lest["grunn"]["2026-09-28"]) == ("drift", "brakk")
    sept = _maanedsrad(side, "2026-09-30")
    assert sept.startswith("30.09.2026 Ja Fiskeridir. · 30.09.2026 Laks")
    assert "brakklagt BarentsWatch · uke 40, 2026 uenige" in sept
    aug = _maanedsrad(side, "2026-08-31")
    assert "ikke brakklagt BarentsWatch · uke 36, 2026" in aug and "uenige" not in aug


PERIODE = re.compile(r"<dt>(Inneværende|Forrige) produksjonsperiode</dt>\s*<dd>(.*?)</dd>", re.S)


def _perioder_paa_siden(side: str) -> dict[str, str]:
    """{«Inneværende»: «uke 44, 2025–uke 44, 2026», …} slik siden skriver dem."""
    ut = {}
    for navn, dd in PERIODE.findall(side):
        m = re.search(r'<span class="fakta-bi">\s*(uke \d+, \d{4}(?:–uke \d+, \d{4})?)', dd)
        if m:
            ut[navn] = m.group(1)
    return ut


def _perioder_i_stripa(lest: dict, siste_uke: str) -> dict[str, str]:
    """De to siste løpene i drift i den brede stripa, skrevet som periodene."""
    uker = sorted(u for u, t in lest["grunn"].items() if t == "drift")
    lop: list[list[str]] = []
    for u in uker:
        if lop and _mandag(lop[-1][-1], 1) == u:
            lop[-1].append(u)
        else:
            lop.append([u])

    def vist(l: list[str]) -> str:
        return visningsord.uke(l[0]) + (
            f"–{visningsord.uke(l[-1])}" if l[-1] != l[0] else "")

    if not lop:
        return {}
    if lop[-1][-1] == siste_uke:
        return {"Inneværende": vist(lop[-1])} | (
            {"Forrige": vist(lop[-2])} if len(lop) > 1 else {})
    return {"Forrige": vist(lop[-1])}


@trenger_bygg
def test_stripa_har_de_samme_grensene_som_produksjonsperiodene(stripelaget):
    """16c tillegg 2: brakkleggingen vises nå ett sted til, og stripa skal
    ikke si noe annet enn periodene under den. For Kviksholmen (10041) er
    periodene på siden de to siste løpene i drift i stripa, uke for uke.
    Hendneset (10204) har verken perioder eller stripe.

    Over alle sidene med stripe: periodene er stripas løp. Stripa leser
    tidsaksen og periodene lusetallserien, så prøven holder to veier til
    de samme grensene sammen.
    """
    side = _side_for("10041")
    paa_siden = _perioder_paa_siden(side)
    assert set(paa_siden) == {"Inneværende", "Forrige"}
    assert paa_siden == _perioder_i_stripa(_les_bred(side), stripelaget.siste_uke)
    assert _perioder_paa_siden(_side_for("10204")) == {} and _les_bred(_side_for("10204")) is None

    ulike, sett = [], 0
    for fil in _lokalitetssider():
        side = fil.read_text(encoding="utf-8")
        lest = _les_bred(side)
        if lest is None:
            continue
        sett += 1
        a, b = _perioder_paa_siden(side), _perioder_i_stripa(lest, stripelaget.siste_uke)
        if a != b:
            ulike.append((fil.parent.name, a, b))
    assert sett > 900
    assert not ulike, f"{len(ulike)} av {sett} sider: {ulike[:4]}"


@trenger_bygg
def test_uker_i_drift_paa_siden_er_lopet_i_tidsaksen(stripelaget, per_lokalitet):
    """16c punkt 2: tallet er ukene siden siste brakklegging slik tidsaksen
    sier dem, og datoen er siste uke hos kilden."""
    blokk = re.compile(r'<dl class="fakta fakta--tett" aria-label="Drift" data-kilde="lusetall" '
                       r'data-gjelder="([\d-]+)" data-nivaa="regnet">(.*?)</dl>', re.S)
    feil, drift, brakk, uten = [], 0, 0, 0
    for fil in _lokalitetssider():
        loknr = fil.parent.name
        side = fil.read_text(encoding="utf-8")
        m = blokk.search(side)
        grunn = [r["stripe__grunn"] for r in per_lokalitet.get(loknr, [])]
        siste = grunn[-1] if grunn else None
        naar_siste = per_lokalitet[loknr][-1]["mandag"] if grunn else ""
        if siste not in ("fisk", "brakk") or naar_siste != stripelaget.siste_uke:
            uten += 1
            if m:
                feil.append((loknr, "tall uten at siste uke er fisk eller brakk"))
            continue
        # Løpet av like uker som ender i siste uke.
        lengde = len(grunn) - max((i for i, g in enumerate(grunn) if g != siste), default=-1) - 1
        fra = per_lokalitet[loknr][len(grunn) - lengde]["mandag"]
        if not m:
            feil.append((loknr, "mangler"))
            continue
        tall = int(re.sub(r"\D", "", re.search(
            r'<span data-felt="uker_i_drift">([^<]*)</span>', m.group(2)).group(1)))
        flat = " ".join(re.sub(r"<[^>]+>", " ", m.group(2)).split())
        ventet = lengde if siste == "fisk" else 0
        ord_ = "siden" if siste == "fisk" else "brakklagt siden"
        if (m.group(1), tall) != (stripelaget.siste_uke, ventet) \
                or f"{ord_} {visningsord.uke(fra)}" not in flat:
            feil.append((loknr, tall, ventet, flat[:80]))
        drift += siste == "fisk"
        brakk += siste == "brakk"
    assert not feil, f"{len(feil)} funn: {feil[:5]}"
    assert drift > 300 and brakk > 200 and uten > 500, (drift, brakk, uten)


UTEN_TALL = re.compile(r'<dt>Uker uten tall</dt><dd>([^<]*)(?:<span class="fakta-etikett">([^<]*)</span>)?')
HULLORD = re.compile(r"([\d ]+) (brakklagt|utenfor lusetellingen|ikke rapportert)")


@trenger_bygg
def test_uten_tall_under_grafen_er_tidsaksens_brakk_og_utenfor(per_lokalitet):
    """16c, tillegg 6: «Uker uten tall» under grafen sier «brakklagt» om
    ukene tidsaksen fører som brakk, og «utenfor lusetellingen» om ukene
    den fører utenfor. Hver side med graf, og delene summerer til tallet.

    MÅLT 26.11.2026 på et delbygg av 40a679a: «N brakklagt» på 1 000 sider,
    og på 51 av dem var noen av ukene utenfor tellingen (12 på alle).

    R1c (03.12.2026): etiketten er «Uker uten tall», og resten heter «ikke
    rapportert», ikke «uforklart». MÅLT i lusetallene 2012–2026:
    `lus_er_rapportert` er usann i 22 607 av de 22 607 ukene uten tall som
    verken er brakklagt eller utenfor tellingen. Ordet sto på 926 sider.
    """
    feil, sider, med_utenfor, med_rest = [], 0, 0, 0
    for fil in _lokalitetssider():
        loknr = fil.parent.name
        side = " ".join(fil.read_text(encoding="utf-8").split())
        assert "<dt>Uten tall</dt>" not in side and "uforklart" not in side, loknr
        m = UTEN_TALL.search(side)
        if not m:
            continue
        sider += 1
        i_alt = int(re.sub(r"\D", "", m.group(1)))
        vist = {hva: int(re.sub(r"\D", "", n)) for n, hva in HULLORD.findall(m.group(2) or "")}
        uten = [r for r in per_lokalitet.get(loknr, []) if r["lus__voksne_hunnlus"] is None]
        ventet = {"brakklagt": sum(r["stripe__grunn"] == "brakk" for r in uten),
                  "utenfor lusetellingen": sum(r["stripe__grunn"] == "utenfor" for r in uten)}
        if any(vist.get(hva, 0) != n for hva, n in ventet.items()) \
                or sum(vist.values()) != i_alt:
            feil.append((loknr, i_alt, vist, ventet))
        med_utenfor += bool(vist.get("utenfor lusetellingen"))
        med_rest += bool(vist.get("ikke rapportert"))
    assert not feil, f"{len(feil)} av {sider} sider: {feil[:4]}"
    assert sider > 900 and med_utenfor > 10 and med_rest > 800, \
        (sider, med_utenfor, med_rest)
