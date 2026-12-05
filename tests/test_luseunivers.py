"""Lakselus i «Tilstanden nå» bare der BarentsWatch teller lus.

BarentsWatch teller lakselus på laksefisk i sjø. For et anlegg på land
eller en slaktemerd er «brakklagt» deres slutning om et anlegg som ikke
skal rapportere lus, ikke en påstand om fisken der (MALING-FUNN-OKTOBER
F4.2, «UNIVERS»). Regelen sto i `fisk_mot_lus()`, og tilstanden spurte
bare om `har_laksefisk`. Nå er den ÉN funksjon, `nettsted.i_luseunivers()`.

MÅLT 25.11.2026 på bygget av 32cfa52 (sluttkontrollen 15b, funn B):
295 lokaliteter som registeret sier ligger på land, viste «Lakselus:
brakklagt». Alle 295 var `er_landbasert` og uten lusrapport i uke 44
hos BarentsWatch, og 287 hadde aldri rapportert lus i 774 uker. Samme
regel tar 40 slaktemerder i sjø. Ingen lokalitet utenfor tellingen viste
et lusetall eller «ikke rapportert», så ingen tall forsvinner.

Nedlastingene bærer kildens verdi, urørt.

De siste prøvene trenger et bygget nettsted (`HAVBRUK_NETTSTED`) og
hoppes over uten.
"""
import csv
import io
import os
import re
from pathlib import Path

import pytest

import nettsted
from tests.test_nettsted import _side, _uke_raa, _uker

LAND = {"er_landbasert": "True", "brakklagt": "True",
        "lus_er_rapportert": "False", "voksne_hunnlus": ""}
SLAKT = {"er_slaktemerd": "True", "brakklagt": "True",
         "lus_er_rapportert": "False", "voksne_hunnlus": ""}


def _lok(uke: dict) -> dict:
    """Det `lokalitetspaastander()` leser, og ikke mer."""
    return {"loknr": "10131", "navn": "DIRDAL", "kommune": "GJESDAL",
            "akva_dato": "2026-11-23", "eierskap_dato": "2026-11-23",
            "lus_serie": [uke], "lus_uker": 1, "lus_fra": uke["dato"],
            "lus_til": uke["dato"], "lus_uten_tall": 1,
            "lus_mangler_tekst": "", "lusetall_snapshots": 1,
            "biolag": {}, "selskap": {}, "tillatelser": [],
            "tillatelseskoder": [], "fisk_mot_lus": []}


@pytest.mark.parametrize("laksefisk, land, slakt, innenfor", [
    ("True", "False", "False", True),
    ("False", "False", "False", False),
    ("True", "True", "False", False),
    ("True", "False", "True", False),
    ("True", "", "False", False),       # et tomt flagg er ikke et nei
])
def test_regelen_er_kildens_tre_flagg(laksefisk, land, slakt, innenfor):
    uke = {"har_laksefisk": laksefisk, "er_landbasert": land,
           "er_slaktemerd": slakt}
    assert nettsted.i_luseunivers(uke) is innenfor


@pytest.mark.parametrize("utenfor", [LAND, SLAKT], ids=["land", "slaktemerd"])
def test_tilstanden_har_ingen_lakselus_utenfor_tellingen(utenfor):
    uke = _uke_raa(dato="2026-10-26", **utenfor)
    assert nettsted.lokalitetspaastander(_lok(uke))["lus"] is None


def test_brakklagt_i_sjo_star_som_for():
    uke = _uke_raa(dato="2026-10-26", brakklagt="True",
                   lus_er_rapportert="False", voksne_hunnlus="")
    lus = nettsted.lokalitetspaastander(_lok(uke))["lus"]
    assert lus["vist"] == "brakklagt" and lus["nivaa"] == "vurdert"


def test_tilstanden_og_samme_uke_spor_den_samme_regelen(monkeypatch):
    """Ett sted å endre: byttes regelen, følger begge leserne med."""
    uke = _uke_raa(dato="2026-10-26", **LAND)
    monkeypatch.setattr(nettsted, "i_luseunivers", lambda u: True)
    assert nettsted.lokalitetspaastander(_lok(uke))["lus"]["vist"] == "brakklagt"

    lok = dict(_lok(uke), biolag={"maaneder": [
        {"dato": "2026-10-31", "har_fisk": "Ja", "arter": "Laks"}]})
    lok["lus_serie"] = [dict(uke, dato="2026-10-26")]
    assert nettsted.fisk_mot_lus(lok)[0]["konflikt"] is True
    monkeypatch.setattr(nettsted, "i_luseunivers", lambda u: False)
    assert nettsted.fisk_mot_lus(lok)[0]["konflikt"] is False


@pytest.mark.parametrize("utenfor", [LAND, SLAKT], ids=["land", "slaktemerd"])
def test_samme_uke_har_ingen_paastand_utenfor_tellingen(utenfor):
    """16c, tillegg 6: «Samme uke» følger tilstanden. Uka er hentet og
    lokaliteten står i den, men BarentsWatch teller ikke lus der: ingen
    verdi i raden, og `utenfor` sier hvorfor.

    MÅLT 26.11.2026 på bygget av 75d71d9 mot tidsaksen: 158 celler på 67
    sider viste «brakklagt» for en uke utenfor tellingen."""
    uke = _uke_raa(dato="2026-10-26", **utenfor)
    lok = dict(_lok(uke), biolag={"maaneder": [
        {"dato": "2026-10-31", "har_fisk": "Ja", "arter": "Laks"}]})
    rad = nettsted.fisk_mot_lus(lok)[0]
    assert rad["bw"] is None and rad["utenfor"] is True
    assert rad["uke"] == "2026-10-26" and rad["konflikt"] is False
    assert rad["fisk_herkomst"]["gjelder"] == "2026-10-31"


def test_samme_uke_i_sjo_har_barentswatchs_paastand():
    uke = _uke_raa(dato="2026-10-26", brakklagt="True",
                   lus_er_rapportert="False", voksne_hunnlus="")
    lok = dict(_lok(uke), biolag={"maaneder": [
        {"dato": "2026-10-31", "har_fisk": "Nei", "arter": ""}]})
    rad = nettsted.fisk_mot_lus(lok)[0]
    assert rad["utenfor"] is False and rad["bw"]["vist"] == "brakklagt"
    assert rad["bw"]["herkomst"]["gjelder"] == "2026-10-26"
    # En uke som ikke er hentet ennå, er ikke «utenfor»: den mangler.
    lok["lus_serie"] = []
    rad = nettsted.fisk_mot_lus(lok)[0]
    assert rad["bw"] is None and rad["utenfor"] is False and rad["uke"] == ""


def test_uker_uten_tall_utenfor_tellingen_er_ikke_brakklagt():
    """16c, tillegg 6: «Uker uten tall» under grafen spør den samme regelen.

    MÅLT 26.11.2026 på et delbygg av 40a679a mot tidsaksen: «N brakklagt»
    sto på 1 000 sider. På 51 var noen av ukene utenfor tellingen (12 303
    av 290 928 uker), og på 12 var alle det, ved siden av «Lusetellingen
    gjelder ikke anlegget i 774 av 774 uker».

    ORDENE ER LESERENS fra R1c (03.12.2026): «Uker uten tall» og «ikke
    rapportert», der det sto «Uten tall» og «uforklart»."""
    serie = _uker(0.1, None, None, None, None, 0.2, brakk=(1, 2, 3))
    serie[2].update(er_landbasert="True")
    serie[3].update(er_slaktemerd="True")
    g = nettsted.lusegraf(serie)
    # Fire uker uten tall: én brakklagt i tellingen, to utenfor, én ingen
    # av delene. De tre summerer til ukene uten tall.
    assert (g["uten_tall"], g["hull_forklart"], g["hull_utenfor"],
            g["hull_uforklart"]) == (4, 1, 2, 1)
    assert g["brakklagt"] == 1
    side = " ".join(_side(lus_serie=serie, lusegraf=g).split())
    assert ('<dt>Uker uten tall</dt><dd>4 <span class="fakta-etikett">1 brakklagt, '
            '2 utenfor lusetellingen, 1 ikke rapportert</span></dd>') in side
    assert "uforklart" not in side


def test_et_anlegg_utenfor_tellingen_har_ingen_brakklagte_uker_under_grafen():
    """Formen på de 12 sidene: noen få tall, og resten av ukene utenfor."""
    serie = _uker(0.0, None, None, None, brakk=(1, 2, 3))
    for uke in serie:
        uke.update(er_landbasert="True")
    g = nettsted.lusegraf(serie)
    assert (g["hull_forklart"], g["hull_utenfor"], g["hull_uforklart"]) == (0, 3, 0)
    assert g["brakklagt"] == 0
    side = " ".join(_side(lus_serie=serie, lusegraf=g).split())
    assert ('<dt>Uker uten tall</dt><dd>3 <span class="fakta-etikett">3 utenfor '
            'lusetellingen</span></dd>') in side
    assert "brakklagt</span></dd>" not in side


def test_i_sjo_staar_uten_tall_som_for():
    serie = _uker(0.1, None, None, 0.2, None, brakk=(1, 2))
    g = nettsted.lusegraf(serie)
    assert (g["hull_forklart"], g["hull_utenfor"], g["hull_uforklart"]) == (2, 0, 1)
    side = " ".join(_side(lus_serie=serie, lusegraf=g).split())
    assert ('<dt>Uker uten tall</dt><dd>3 <span class="fakta-etikett">2 brakklagt, '
            '1 ikke rapportert</span></dd>') in side


def test_tidsaksens_rad_sier_selv_om_uka_er_utenfor():
    """Den korte grafen leser tidsaksen, som ikke bærer kildens tre flagg:
    `utenfor` på raden svarer, og regelen spørres ikke en gang til."""
    assert nettsted._utenfor_tellingen({"utenfor": True}) is True
    assert nettsted._utenfor_tellingen({"utenfor": False}) is False
    assert nettsted._utenfor_tellingen(_uke_raa()) is False
    assert nettsted._utenfor_tellingen(_uke_raa(**LAND)) is True


def test_nedlastingen_har_kildens_brakklagt():
    uke = _uke_raa(dato="2026-10-26", **LAND)
    tekst = nettsted.csv_tekst(_lok(uke), ["Data levert av BarentsWatch"],
                               "2026-11-26")
    data = [l for l in tekst.splitlines() if not l.startswith("#")]
    rad = next(csv.DictReader(io.StringIO("\n".join(data))))
    assert rad["brakklagt"] == "True"


# --------------------------------------------------- mot portens bygg

NETTSTED = Path(os.environ.get("HAVBRUK_NETTSTED", "") or "/finnes-ikke")
trenger_bygg = pytest.mark.skipif(
    not (NETTSTED / "index.html").is_file() or not (NETTSTED / "lokalitet").is_dir(),
    reason="HAVBRUK_NETTSTED peker ikke på et bygg med lokalitetssider")


@trenger_bygg
def test_ingen_lokalitet_paa_land_har_lakselus_i_tilstanden():
    """Registerets «på land» i undertittelen, og ingen lakselusrad.

    Målt mot registeret og ikke mot BarentsWatchs flagg, som ikke står på
    siden. MÅLT 25.11.2026 i uke 44: alle 399 lokaliteter på land som står
    hos BarentsWatch, var landbaserte der også. Sier de to kildene noe
    annet en dag, skal noen se på det.
    """
    funn = []
    sider = 0
    for fil in sorted((NETTSTED / "lokalitet").glob("*/index.html")):
        side = fil.read_text(encoding="utf-8")
        hode = side.split('id="tilstand-tittel"', 1)
        if len(hode) < 2 or not re.search(r"·\s*på land\s*·", hode[0]):
            continue
        sider += 1
        tilstand = hode[1].split("</section>", 1)[0]
        if "<dt>Lakselus</dt>" in tilstand:
            funn.append(fil.parent.name)
    assert sider, "fant ingen lokalitet på land"
    assert not funn, f"{len(funn)} på land med lakselus i tilstanden: {funn[:8]}"
