"""Forsiden fra økt 16b (23.11.2026): de tre flatene og tallbåndet.

  1. Flate c er ÉN endring med navn, valgt etter en regel i koden: flest
     tonn berørt, der en kapasitetsendring teller endringen og et
     eierskifte kapasiteten på tillatelsene som gikk fra samme eier til
     samme eier (R1c, 03.12.2026). Ellers en ny lokalitet. Et navn som
     kan være en person, står aldri der.
  2. Havbruksfondet står først så lenge fordelingen ikke er kommet, og i
     sju dager etter fasiten, også ved bom. Så står det sist. Tekstene i
     de to første flatene er Heines fra R1c (03.12.2026).
  3. Tallbåndet: startdatoen og ukene på rad uten hull, målt fra
     snapshotene. Et hull vises som et hull.
  4. Ingen tall i forsidens mal for flatene, og ingen anslagstall på den
     bygde forsiden (regelen fra 10.11.2026, i BRIEF fra 16b).

De siste prøvene trenger et bygget nettsted og kjøres i porten.
"""
import html
import json
import os
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

import nettsted

MALER = Path(__file__).resolve().parent.parent / "maler"


# --------------------------------------------------------- ukas endring


def _h(slag, felt, eid, fra="", til="", **mer):
    return {"type": slag, "kildefelt": felt, "entity_id": eid, "fra": fra, "til": til,
            "fra_fil": mer.pop("fra_fil", fra), "til_fil": mer.pop("til_fil", til),
            "gjelder": mer.pop("gjelder", eid), "gjelder_url": mer.pop("url", f"/x/{eid}/"),
            "kilde": mer.pop("kilde", ""), **mer}


def _felles(person: set[str] = frozenset()):
    eierskap = {
        "T-1": {"eier_orgnr": "911111111", "eier_navn": "STOR LAKS AS",
                "eier_type": "LimitedLiabilityCompany", "kapasitet": "3600.0",
                "kapasitet_enhet": "TN", "lokaliteter": "10001"},
        "T-2": {"eier_orgnr": "922222222", "eier_navn": "LITEN LAKS AS",
                "eier_type": "LimitedLiabilityCompany", "kapasitet": "780.0",
                "kapasitet_enhet": "TN", "lokaliteter": "45311; 10001"},
        "T-3": {"eier_orgnr": "933333333", "eier_navn": "STYKK AS",
                "eier_type": "LimitedLiabilityCompany", "kapasitet": "90000.0",
                "kapasitet_enhet": "STK"},
        "T-4": {"eier_orgnr": "911111111", "eier_navn": "STOR LAKS AS",
                "eier_type": "LimitedLiabilityCompany", "kapasitet": "780.0",
                "kapasitet_enhet": "TN", "lokaliteter": "45311"},
    }
    for nr in person:
        eierskap[nr]["eier_type"] = "SoleProprietorship"
    per_eier: dict[str, list[str]] = {}
    for nr, t in eierskap.items():
        per_eier.setdefault(t["eier_orgnr"], []).append(nr)
    akva = {"10001": {"kapasitet": "3120.0", "kapasitet_enhet": "TN", "kommune": "HITRA"},
            "45311": {"kapasitet": "1200.0", "kapasitet_enhet": "TN",
                      "kommune": "HJELMELAND"}}
    return SimpleNamespace(eierskap=eierskap, akva=akva, tillatelser_per_eier=per_eier)


def _tekst(ledd) -> str:
    return "".join(s["tekst"] for s in ledd) if ledd else ""


def _skifte(nr: str, fra: str, til: str, fra_navn: str, til_navn: str) -> list[dict]:
    """Radene et eierskifte gir når typen og formen er de samme før og
    etter: organisasjonsnummeret og navnet."""
    return [_h("eierskap", "eier_orgnr", nr, fra, til),
            _h("eierskap", "eier_navn", nr, fra_navn, til_navn)]


def test_stoerst_kapasitetsendring_i_tonn_vinner():
    rader = [_h("tillatelse", "kapasitet", "T-2", "780", "900"),
             _h("tillatelse", "kapasitet", "T-1", "3 600", "3 640"),
             # STYKK, ikke tonn: et større tall, men ikke i tonn.
             _h("tillatelse", "kapasitet", "T-3", "90 000", "120 000")]
    ledd = nettsted.ukas_endring({"ledet": rader}, _felles())
    assert _tekst(ledd) == ("Liten Laks AS: kapasiteten på tillatelse T-2 økte fra 780 "
                            "til 900 tonn.")
    navn = [s for s in ledd if s["url"]]
    assert navn == [{"tekst": "Liten Laks AS", "url": "/selskap/922222222/",
                     "felt": "eier_navn", "kode": False}]
    assert [s["tekst"] for s in ledd if s["kode"]] == ["T-2"]


def test_en_lokalitet_kan_vinne_og_nedgang_er_nedgang():
    rader = [_h("tillatelse", "kapasitet", "T-2", "780", "800"),
             _h("lokalitet", "kapasitet", "10001", "3 120", "2 340",
                gjelder="Ulvan", url="/lokalitet/10001/")]
    assert _tekst(nettsted.ukas_endring({"ledet": rader}, _felles())) == (
        "Ulvan i Hitra: kapasiteten gikk ned fra 3 120 til 2 340 tonn.")


def test_flest_tonn_vinner_paa_tvers_av_slagene():
    """R1c punkt 5: en kapasitetsendring teller endringen i tonn, et
    eierskifte kapasiteten på tillatelsene som skiftet eier. Til R1c sto
    kapasitetsendringen alltid først."""
    skifte = _skifte("T-2", "988888888", "922222222", "Gammel Laks AS", "Liten Laks AS")
    liten = _h("tillatelse", "kapasitet", "T-1", "3 600", "3 720")
    stor = _h("lokalitet", "kapasitet", "10001", "3 120", "2 220",
              gjelder="Ulvan", url="/lokalitet/10001/")
    # 780 tonn skiftet eier, 120 tonn endret seg.
    assert _tekst(nettsted.ukas_endring({"ledet": [liten] + skifte}, _felles())) == (
        "Tillatelse T-2 i Hitra og Hjelmeland gikk fra Gammel Laks AS til Liten Laks AS.")
    # 900 tonn endret seg, 780 tonn skiftet eier.
    assert _tekst(nettsted.ukas_endring({"ledet": skifte + [stor, liten]}, _felles())) == (
        "Ulvan i Hitra: kapasiteten gikk ned fra 3 120 til 2 220 tonn.")


def test_eierskifter_med_samme_fra_og_til_samles_i_en_setning():
    rader = (_skifte("T-4", "922222222", "911111111", "Liten Laks AS", "Stor Laks AS")
             + _skifte("T-1", "922222222", "911111111", "Liten Laks AS", "Stor Laks AS")
             # En annen forrige eier er et annet skifte, og et mindre.
             + _skifte("T-2", "988888888", "922222222", "Gammel Laks AS", "Liten Laks AS"))
    ledd = nettsted.ukas_endring({"ledet": rader}, _felles())
    assert _tekst(ledd) == ("2 tillatelser i Hitra og Hjelmeland gikk fra Liten Laks AS "
                            "til Stor Laks AS.")
    # BEGGE NAVNENE ER FELTMERKET, og begge har en selskapsside her.
    assert [(s["tekst"], s["url"]) for s in ledd if s["felt"]] == [
        ("Liten Laks AS", "/selskap/922222222/"), ("Stor Laks AS", "/selskap/911111111/")]
    assert {s["felt"] for s in ledd if s["felt"]} == {"eier_navn"}


def test_forrige_eier_uten_selskapsside_staar_uten_lenke():
    """Den som ga fra seg sin siste tillatelse, har ingen selskapsside.
    Navnet står, feltmerket, uten lenke."""
    rader = _skifte("T-1", "988888888", "911111111", "Gammel Laks AS", "Stor Laks AS")
    ledd = nettsted.ukas_endring({"ledet": rader}, _felles())
    assert _tekst(ledd) == "Tillatelse T-1 i Hitra gikk fra Gammel Laks AS til Stor Laks AS."
    assert {"tekst": "Gammel Laks AS", "url": "", "felt": "eier_navn", "kode": False} in ledd
    assert [s["tekst"] for s in ledd if s["kode"]] == ["T-1"]


def test_en_person_som_eier_hoppes_over():
    """Den største endringen gjelder en tillatelse med en eier kilden
    klassifiserer som person. Den står ikke; den neste gjør det."""
    rader = [_h("tillatelse", "kapasitet", "T-1", "3 600", "4 000"),
             _h("tillatelse", "kapasitet", "T-2", "780", "800")]
    ledd = nettsted.ukas_endring({"ledet": rader}, _felles(person={"T-1"}))
    assert _tekst(ledd).startswith("Liten Laks AS:")
    assert "Stor Laks" not in _tekst(ledd)
    # DET SAMME FOR ET EIERSKIFTE til en person.
    skifte = _skifte("T-1", "988888888", "911111111", "Gammel Laks AS", "Stor Laks AS")
    assert nettsted.ukas_endring({"ledet": skifte}, _felles(person={"T-1"})) is None


def test_den_forrige_eieren_proeves_ogsaa_paa_personregelen():
    """Eierskiftet nevner to eiere. Den forrige står ikke i snapshotet
    lenger, så regelen spør det ukas rader sier om den FØR skiftet."""
    skifte = _skifte("T-1", "988888888", "911111111", "Gammel Laks AS", "Stor Laks AS")
    for rad in (
            # Typen før skiftet, i registerets ord.
            _h("eierskap", "eier_type", "T-1", "enkeltpersonforetak", "aksjeselskap",
               fra_fil="SoleProprietorship", til_fil="LimitedLiabilityCompany"),
            # Formen før skiftet, i Brønnøysundregistrenes kode.
            _h("eierskap", "organisasjonsform", "T-1", "ENK", "AS")):
        assert nettsted.ukas_endring({"ledet": skifte + [rad]}, _felles()) is None
    # NAVNET ender på en personform.
    ans = _skifte("T-1", "988888888", "911111111", "TESTVIK OG STRAUM ANS", "Stor Laks AS")
    assert nettsted.ukas_endring({"ledet": ans}, _felles()) is None


def test_ukjent_forrige_eier_staar_uten_navn():
    """Sier radene ikke hva den forrige eieren var, står skiftet som i
    16b: uten navnet dens."""
    skifte = _skifte("T-1", "988888888", "911111111", "Gammel Laks AS", "Stor Laks AS")
    venter = "Tillatelse T-1 i Hitra fikk ny eier: Stor Laks AS."
    # Typen ble oppgitt for første gang denne uka: den var ukjent før.
    foerste = _h("felt_ny", "eier_type", "T-1", "", "aksjeselskap",
                 fra_fil="", til_fil="LimitedLiabilityCompany")
    assert _tekst(nettsted.ukas_endring({"ledet": skifte + [foerste]}, _felles())) == venter
    # Raden kan ligge blant de tekniske; den leses av alle ukas rader.
    assert _tekst(nettsted.ukas_endring(
        {"ledet": skifte, "hendelser": skifte + [foerste]}, _felles())) == venter
    # Uka har ingen rad om navnet.
    assert _tekst(nettsted.ukas_endring({"ledet": skifte[:1]}, _felles())) == venter
    # Tillatelsen hadde ingen eier før.
    ny = _skifte("T-1", "", "911111111", "", "Stor Laks AS")
    assert _tekst(nettsted.ukas_endring({"ledet": ny}, _felles())) == venter


def test_enhetsbytte_samme_uke_er_ikke_en_endring_i_tonn():
    """MÅLT 03.12.2026: 5 av 64 kapasitetsrader i de 15 ukene byttet fra
    stykk til tonn samme uke, og uke 45 sto med «gikk ned fra 2 500 000
    til 900 tonn». Tallet før er ikke i tonn."""
    bytte = [_h("tillatelse", "kapasitet", "T-1", "2 500 000", "3 600"),
             _h("tillatelse", "kapasitet_enhet", "T-1", "stykk", "tonn")]
    annen = _h("tillatelse", "kapasitet", "T-2", "780", "800")
    assert _tekst(nettsted.ukas_endring({"ledet": bytte + [annen]}, _felles())).startswith(
        "Liten Laks AS: kapasiteten på tillatelse T-2 økte fra 780 til 800 tonn.")
    assert nettsted.ukas_endring({"ledet": bytte}, _felles()) is None
    # Enhetsraden kan ligge blant de tekniske; den leses av alle ukas rader.
    assert nettsted.ukas_endring({"ledet": bytte[:1], "hendelser": bytte}, _felles()) is None


def test_kommunene_viker_for_avsnittsgrensa():
    """Setningen er ett avsnitt i flata. Blir den for lang med kommunene
    ved navn, står antallet; holder ikke det, står ingen."""
    felles = _felles()
    lange = {"10001": "KOMMUNE MED ET SVÆRT LANGT NAVN I NORD",
             "45311": "EN ANNEN KOMMUNE MED ET LANGT NAVN"}
    for lok, navn in lange.items():
        felles.akva[lok]["kommune"] = navn
    rader = _skifte("T-2", "988888888", "922222222", "Gammel Laks AS", "Liten Laks AS")
    tekst = _tekst(nettsted.ukas_endring({"ledet": rader}, felles))
    assert tekst == "Tillatelse T-2 i 2 kommuner gikk fra Gammel Laks AS til Liten Laks AS."
    langt = "Laks " * 11 + "AS"
    rader = _skifte("T-2", "988888888", "922222222", langt, "Liten Laks AS")
    tekst = _tekst(nettsted.ukas_endring({"ledet": rader}, felles))
    assert tekst == f"Tillatelse T-2 gikk fra {langt} til Liten Laks AS."
    assert len(tekst) <= 110 < len(tekst) + len(" i 2 kommuner")


def test_en_setning_som_ikke_faar_plass_i_ett_avsnitt_staar_ikke():
    """R1c punkt 6: ukesiden bruker de samme setningene, for hver uke. Et
    avsnitt over grensa stopper bygget i porten, en mandag ingen ser på.
    Får ingen form av setningen plass, står skiftet uten navn: `ledd` er
    None, og forsiden tar den neste."""
    felles = _felles()
    langt = "Laks " * 15 + "AS"
    skifte = _skifte("T-2", "988888888", "922222222", langt, "Liten Laks AS")
    assert len(f"Tillatelse T-2 gikk fra {langt} til Liten Laks AS.") > 110
    [s] = nettsted.eierskifter(skifte, felles)
    assert s["ledd"] is None
    assert (s["numre"], s["tonn"]) == (["T-2"], 780.0), "skiftet telles fortsatt"
    assert nettsted.ukas_endring({"ledet": skifte}, felles) is None
    # DEN NESTE STÅR, selv om den gjelder færre tonn: 40 mot 780.
    liten = _h("tillatelse", "kapasitet", "T-1", "3 600", "3 640")
    assert _tekst(nettsted.ukas_endring({"ledet": skifte + [liten]}, felles)) == (
        "Stor Laks AS: kapasiteten på tillatelse T-1 økte fra 3 600 til 3 640 tonn.")
    # DET SAMME FOR EN KAPASITETSSETNING med et navn som ikke får plass.
    # Ni «Laks» går (109 tegn), ti gjør det ikke (114).
    felles.eierskap["T-1"]["eier_navn"] = ("Laks " * 9 + "AS").upper()
    assert len(_tekst(nettsted.ukas_endring({"ledet": [liten]}, felles))) == 109
    felles.eierskap["T-1"]["eier_navn"] = ("Laks " * 10 + "AS").upper()
    assert nettsted.ukas_endring({"ledet": [liten]}, felles) is None


def test_den_nye_eierens_navn_er_ukas_og_ikke_dagens():
    """MÅLT 03.12.2026: N-R-0056 gikk i uke 38 til Klubban AS, som i uke
    44 skiftet navn til Heimsjyen Laks AS. Raden på ukesiden for uke 38
    sier Klubban AS, og setningen over tabellen skal si det samme. Lenken
    går til selskapet, som er det samme organisasjonsnummeret."""
    felles = _felles()
    skifte = _skifte("T-1", "988888888", "911111111", "Gammel Laks AS", "Klubben AS")
    ledd = nettsted.ukas_endring({"ledet": skifte}, felles)
    assert _tekst(ledd) == "Tillatelse T-1 i Hitra gikk fra Gammel Laks AS til Klubben AS."
    assert {"tekst": "Klubben AS", "url": "/selskap/911111111/",
            "felt": "eier_navn", "kode": False} in ledd
    # UTEN EN RAD OM NAVNET står snapshotets: det var likt før og etter.
    assert _tekst(nettsted.ukas_endring({"ledet": skifte[:1]}, felles)) == (
        "Tillatelse T-1 i Hitra fikk ny eier: Stor Laks AS.")
    # ER RADENE UENIGE om navnet, står også snapshotets.
    to = (_skifte("T-1", "922222222", "911111111", "Liten Laks AS", "Klubben AS")
          + _skifte("T-4", "922222222", "911111111", "Liten Laks AS", "Stor Laks AS"))
    assert _tekst(nettsted.ukas_endring({"ledet": to}, felles)) == (
        "2 tillatelser i Hitra og Hjelmeland gikk fra Liten Laks AS til Stor Laks AS.")
    # ET NAVN SOM ENDER PÅ EN PERSONFORM, står ikke, heller ikke når det
    # er ukas navn på den nye eieren.
    ans = _skifte("T-1", "988888888", "911111111", "Gammel Laks AS", "TESTVIK OG STRAUM ANS")
    assert nettsted.ukas_endring({"ledet": ans}, felles) is None


def test_ellers_et_eierskifte_uten_tonn_og_ellers_en_ny_lokalitet():
    ny = _h("ny", "navn", "45311", gjelder="Breivik", url="/lokalitet/45311/",
            kilde="akvakultur")
    # T-3 måles i stykk: null tonn, men fortsatt et eierskifte med navn.
    skifte = _skifte("T-3", "988888888", "933333333", "Gammel Laks AS", "Stykk AS")
    assert _tekst(nettsted.ukas_endring({"ledet": [ny] + skifte}, _felles())) == (
        "Tillatelse T-3 gikk fra Gammel Laks AS til Stykk AS.")
    assert _tekst(nettsted.ukas_endring({"ledet": [ny]}, _felles())) == (
        "Ny lokalitet: Breivik i Hjelmeland.")


def test_uten_noen_av_dem_staar_ingen_flate_og_ingen_ingen_linje():
    rader = [_h("biomasse", "har_fisk", "10001", "Nei", "Ja"),
             _h("tillatelse", "kapasitet", "T-3", "90 000", "120 000")]
    assert nettsted.ukas_endring({"ledet": rader}, _felles()) is None
    assert nettsted.ukas_endring(None, _felles()) is None


# UKE 49, 2026, slik registrene sto 03.12.2026 (eierskap og akvakultur
# hentet 30.11.2026). Heines eksempel i R1c punkt 5: forsiden viste
# Akvafuture AS og 49 tonn den uka ti tillatelser gikk fra Nova Sea AS til
# Mowi ASA. Ukefila i bygget holder radene mot denne tabellen, se
# `test_ukefila_for_uke_49_har_radene_proeven_er_frosset_paa`.
#
# (tillatelse, kapasitet, enhet, lokalitet). Seks av de ti er
# algetillatelser målt i dekar; tonnene er de fire andre: 2 570.
NOVA_TIL_MOWI = (("N-L-0031", "520.0", "TN", "10978"), ("N-L-0079", "780.0", "TN", "45294"),
                 ("N-L-0080", "780.0", "TN", "45294"), ("N-L-0081", "490.0", "TN", "45294"),
                 *((f"N-ME-090{i}", "50.0", "DA", "39857") for i in range(1, 7)))
# (tillatelse, fra, til, eier, organisasjonsnummer)
KAPASITET_49 = (("N-VS-0013", "827", "876", "AKVAFUTURE AS", "996482537"),
                ("N-VS-0014", "827", "876", "AKVAFUTURE AS", "996482537"),
                ("N-VS-0015", "530", "561", "AKVAFUTURE AS", "996482537"),
                ("N-FE-0002", "983", "1 015", "WENBERG FISKEOPPDRETT AS", "937504446"))
KOMMUNE_49 = {"10978": "LURØY", "45294": "LURØY", "39857": "MELØY", "45098": "IBESTAD"}


def _uke_49():
    aksje = {"eier_type": "LimitedLiabilityCompany", "organisasjonsform": "AS"}
    mowi = {"eier_orgnr": "964118191", "eier_navn": "MOWI ASA",
            "eier_type": "PublicLimitedCompany", "organisasjonsform": "ASA"}
    eierskap = {nr: {**mowi, "kapasitet": kap, "kapasitet_enhet": enhet, "lokaliteter": lok}
                for nr, kap, enhet, lok in NOVA_TIL_MOWI}
    eierskap["TF-I-0004"] = {"eier_orgnr": "925155748", "eier_navn": "KIME AKVA AS", **aksje,
                             "kapasitet": "780.0", "kapasitet_enhet": "TN",
                             "lokaliteter": "45098"}
    rader = []
    for nr, *_ in NOVA_TIL_MOWI:
        rader += _skifte(nr, "961056268", "964118191", "Nova Sea AS", "Mowi ASA")
        rader += [_h("eierskap", "eier_type", nr, "aksjeselskap", "allmennaksjeselskap",
                     fra_fil="LimitedLiabilityCompany", til_fil="PublicLimitedCompany"),
                  _h("eierskap", "organisasjonsform", nr, "AS", "ASA")]
    rader += _skifte("TF-I-0004", "998030919", "925155748",
                     "Vesterålen Havbruk AS", "Kime Akva AS")
    for nr, fra, til, navn, orgnr in KAPASITET_49:
        eierskap[nr] = {"eier_orgnr": orgnr, "eier_navn": navn, **aksje,
                        "kapasitet": re.sub(r"\D", "", til) + ".0",
                        "kapasitet_enhet": "TN"}
        rader.append(_h("tillatelse", "kapasitet", nr, fra, til))
    per_eier: dict[str, list[str]] = {}
    for nr, t in eierskap.items():
        per_eier.setdefault(t["eier_orgnr"], []).append(nr)
    akva = {lok: {"kommune": kommune} for lok, kommune in KOMMUNE_49.items()}
    return rader, SimpleNamespace(eierskap=eierskap, akva=akva, tillatelser_per_eier=per_eier)


def test_uke_49_gir_eierskiftet_fra_nova_sea_til_mowi():
    """Prøven Heine ba om (R1c punkt 5): uke 49 skal gi Nova Sea AS til
    Mowi ASA, ti tillatelser i Lurøy og Meløy, ikke Akvafuture AS og 49
    tonn."""
    rader, felles = _uke_49()
    assert len(rader) == 46
    ledd = nettsted.ukas_endring({"ledet": rader}, felles)
    assert _tekst(ledd) == "10 tillatelser i Lurøy og Meløy gikk fra Nova Sea AS til Mowi ASA."
    # Nova Sea AS sto uten tillatelser 30.11.2026 og har ingen selskapsside.
    assert [(s["tekst"], s["url"]) for s in ledd if s["felt"]] == [
        ("Nova Sea AS", ""), ("Mowi ASA", "/selskap/964118191/")]
    # UTEN SKIFTET TIL MOWI står det nest største, også det et eierskifte:
    # 780 tonn mot 49.
    resten = [r for r in rader if r["entity_id"] not in {nr for nr, *_ in NOVA_TIL_MOWI}]
    assert _tekst(nettsted.ukas_endring({"ledet": resten}, felles)) == (
        "Tillatelse TF-I-0004 i Ibestad gikk fra Vesterålen Havbruk AS til Kime Akva AS.")
    # OG UTEN EIERSKIFTENE, setningen forsiden viste 03.12.2026.
    kapasitet = [r for r in rader if r["kildefelt"] == "kapasitet"]
    assert _tekst(nettsted.ukas_endring({"ledet": kapasitet}, felles)) == (
        "Akvafuture AS: kapasiteten på tillatelse N-VS-0013 økte fra 827 til 876 tonn.")


# --------------------------------------------- havbruksfondet først


def _k2(avgjorte: int = 0, neste: str | None = "2026-12-28") -> dict:
    """Brakkleggingen slik `_maskintyper()` skriver den: én rad per område
    i den siste låste uka, og den eldste åpne uka som `neste`."""
    return {"navn": "Brakklegging per produksjonsområde", "sti": "/fasiten/brakklegging/",
            "slug": "brakklegging", "avgjorte_uker": avgjorte,
            "siste": {"uke": "2026-W48", "rader": [{} for _ in range(13)]},
            "neste": {"uke": "2026-W46", "aapner": neste} if neste else None}


def _flater(monkeypatch, i_dag: str, hentet: str | None, publisert: bool = False,
            typer: list[dict] | None = None):
    venter = "Har ikke fått svar ennå" if publisert else "Venter på fordelingen"
    d = {"navn": "Havbruksfondet 2026", "sti": "/fasiten/havbruksfondet-2026/",
         "aar": 2026,
         "forseglinger": [{"dato": "2026-10-12"}, {"dato": "2026-11-09"}],
         "kommuner": 143, "status": {"publisert": publisert, "lest": False},
         "oppsummert": venter if hentet is None else "9 har fått svar: 2 traff, 7 bom",
         "fasit": None if hentet is None else {"hentet": hentet}}
    monkeypatch.setattr(nettsted, "bygg_fasiten", lambda felles: {
        "havbruksfond": d, "hovedtyper": [_k2()] if typer is None else typer})
    monkeypatch.setattr(nettsted, "byggedato", lambda: i_dag)
    monkeypatch.setattr(nettsted, "ukas_endring", lambda uke, felles: None)
    return nettsted.forsideflater(None, None)


FONDET = "Hvor stor del av havbruksfondet hver av de 143 kommunene får i 2026."
BRAKK = "Hver uke låser vi et anslag for brakkleggingen i de 13 produksjonsområdene."


def test_havbruksfondet_staar_foerst_til_sju_dager_etter_fasiten(monkeypatch):
    uten = _flater(monkeypatch, "2026-11-23", None)
    assert [f["etikett"] for f in uten] == ["Havbruksfondet 2026",
                                           "Brakklegging per produksjonsområde"]
    # HEINES TEKSTER (R1c), ett avsnitt per linje.
    assert uten[0]["tekst"] == (
        FONDET + "\nLåst 12. oktober og 9. november, før fordelingen er publisert.")
    assert uten[1]["tekst"] == BRAKK + "\nFørste svar kommer 28. desember."
    # Også ved bom: sju dager etter fasiten står det først, så sist.
    assert _flater(monkeypatch, "2026-12-08", "2026-12-01T09:00:00+00:00")[0][
        "etikett"] == "Havbruksfondet 2026"
    etter = _flater(monkeypatch, "2026-12-09", "2026-12-01T09:00:00+00:00")
    assert etter[-1]["etikett"] == "Havbruksfondet 2026"
    # STATUSEN NÅR FORDELINGEN ER KOMMET, som før R1c.
    assert etter[-1]["tekst"] == (
        FONDET + "\nLåst 12. oktober og 9. november. 9 har fått svar: 2 traff, 7 bom.")


def test_fondet_sier_ikke_foer_fordelingen_naar_den_er_publisert(monkeypatch):
    """Regnearket er arkivert, men fasiten er ikke kvittert. «Før
    fordelingen er publisert» ville vært usant den dagen."""
    [fondet, _brakk] = _flater(monkeypatch, "2026-12-20", None, publisert=True)
    assert fondet["tekst"] == (
        FONDET + "\nLåst 12. oktober og 9. november. Har ikke fått svar ennå.")


def test_brakkleggingen_sier_foerste_svar_til_en_uke_har_faatt_svar(monkeypatch):
    def brakk(**k):
        return _flater(monkeypatch, "2026-11-23", None, typer=[_k2(**k)])[1]["tekst"]
    assert brakk() == BRAKK + "\nFørste svar kommer 28. desember."
    assert brakk(avgjorte=1, neste="2027-01-04") == (
        BRAKK + "\n1 uke har fått svar. Neste: 4. januar.")
    assert brakk(avgjorte=3, neste="2027-01-18") == (
        BRAKK + "\n3 uker har fått svar. Neste: 18. januar.")
    # Ingen åpen uke: ingen dato å love.
    assert brakk(avgjorte=3, neste=None) == BRAKK + "\n3 uker har fått svar."
    assert brakk(neste=None) == BRAKK


def test_brakkleggingen_velges_paa_navnet_ikke_paa_plassen(monkeypatch):
    """Setningen gjelder brakkleggingen. En annen hovedtype først skal
    ikke få den, og uten brakkleggingen står bare fondet."""
    annen = dict(_k2(), slug="voksne-hunnlus", navn="Voksne hunnlus",
                 sti="/fasiten/voksne-hunnlus/")
    flater = _flater(monkeypatch, "2026-11-23", None, typer=[annen, _k2()])
    assert [f["etikett"] for f in flater] == ["Havbruksfondet 2026",
                                             "Brakklegging per produksjonsområde"]
    assert [f["etikett"] for f in _flater(monkeypatch, "2026-11-23", None,
                                          typer=[annen])] == ["Havbruksfondet 2026"]


def test_hver_linje_i_flatene_er_innenfor_avsnittsgrensa(monkeypatch):
    """Malen skriver ett avsnitt per linje. Sammen er de to setningene i
    fondsflata over grensa; hver for seg er de under, også med status."""
    import publiseringsvakt
    for hentet, publisert in ((None, False), (None, True),
                              ("2026-12-01T09:00:00+00:00", True)):
        flater = _flater(monkeypatch, "2026-12-02", hentet, publisert=publisert,
                         typer=[_k2(avgjorte=12, neste="2027-03-22")])
        for f in flater:
            for linje in f["tekst"].split("\n"):
                assert len(linje) <= publiseringsvakt.AVSNITTSGRENSE, linje


# --------------------------------------------------------- tallbåndet


def test_ukene_paa_rad_og_hullene():
    uker = ["2026-08-17", "2026-08-24", "2026-08-31"]
    assert nettsted.arkivrekke(uker) == {
        "fra": "2026-08-17", "fra_rad": "2026-08-17", "paa_rad": 3, "hull": []}
    # To hentinger i samme uke er én uke; en uke uten er et hull.
    med_hull = ["2026-08-16", "2026-08-17", "2026-08-24", "2026-09-14", "2026-09-21"]
    assert nettsted.arkivrekke(med_hull) == {
        "fra": "2026-08-16", "fra_rad": "2026-09-14", "paa_rad": 2,
        "hull": ["uke 36, 2026", "uke 37, 2026"]}
    assert nettsted.arkivrekke([])["paa_rad"] == 0


def test_ingen_tall_i_malen_for_flatene_og_tallbaandet():
    mal = re.sub(r"\{#.*?#\}", "", (MALER / "forside.html.j2").read_text(encoding="utf-8"),
                 flags=re.S)
    flater = re.search(r'<section class="ark flater".*?</section>', mal, re.S).group(0)
    baand = re.search(r'<ul class="arkivtall">.*?</ul>', mal, re.S).group(0)
    for del_ in (flater, baand):
        uten_kode = re.sub(r"\{\{.*?\}\}|\{%.*?%\}", "", del_, flags=re.S)
        assert not re.findall(r"\d", re.sub(r"<[^>]+>", "", uten_kode)), del_[:80]


# ------------------------------------------------- mot portens bygg

NETTSTED = Path(os.environ.get("HAVBRUK_NETTSTED", "") or "/finnes-ikke")
trenger_bygg = pytest.mark.skipif(
    not (NETTSTED / "index.html").exists(),
    reason="HAVBRUK_NETTSTED peker ikke på et bygget nettsted")


@trenger_bygg
def test_ingen_anslagstall_paa_forsiden(ekte_maskin):
    """Forsiden sier hva som er låst og når svaret kommer, aldri hva
    anslaget var. Hvert anslag og hver referanse med desimaler i
    fasiten.json, slik siden ville skrevet det, står ikke på forsiden."""
    if not ekte_maskin:
        pytest.skip("datarepoet med fasiten.json ligger ikke ved siden av")
    import skaar_anslag
    from visningsord import tall
    f = json.loads(skaar_anslag.FASIT.read_text(encoding="utf-8"))
    tekst = " ".join(re.sub(r"<[^>]+>", " ",
                            (NETTSTED / "index.html").read_text("utf-8")).split())
    verdier = {tall(r[k]) for r in f["anslag"] for k in ("anslag", "referanse_a", "referanse_b")
               if isinstance(r[k], float) and r[k] != int(r[k])}
    assert verdier, "fasiten har ingen tall med desimaler; prøven ser ingenting"
    assert sorted(v for v in verdier if v in tekst) == []
    # FLATENE STÅR DER, så prøven over ikke er grønn av at de mangler.
    # Setningene er de som står hver uke, ikke statusen etter dem.
    assert "Hver uke låser vi et anslag for brakkleggingen i de " in tekst
    assert "Hvor stor del av havbruksfondet hver av de " in tekst


@trenger_bygg
def test_ukefila_for_uke_49_har_radene_proeven_er_frosset_paa():
    """`_uke_49()` er skrevet av etter uke 49. Ukefila ligger i hvert bygg,
    og den skal ha de samme eierskiftene og kapasitetsendringene: endrer
    den seg, er det prøven over som har mistet grunnlaget sitt."""
    fil = NETTSTED / "endringer" / "2026-49" / "endringer.json"
    rader = json.loads(fil.read_text(encoding="utf-8"))["hendelser"]

    def nr(rad: dict) -> str:
        return rad["gjelder"].removeprefix("Tillatelse ")

    def siffer(verdi: str) -> str:
        return re.sub(r"\D", "", verdi)

    skifter = {(nr(r), r["fra"], r["til"]) for r in rader if r["felt"] == "eier_orgnr"}
    assert skifter == ({(n, "961056268", "964118191") for n, *_ in NOVA_TIL_MOWI}
                       | {("TF-I-0004", "998030919", "925155748")})
    navn = {(r["fra"], r["til"]) for r in rader if r["felt"] == "eier_navn"}
    assert navn == {("Nova Sea AS", "Mowi ASA"), ("Vesterålen Havbruk AS", "Kime Akva AS")}
    kapasitet = {(nr(r), siffer(r["fra"]), siffer(r["til"]))
                 for r in rader if r["felt"] == "kapasitet"}
    assert kapasitet == {(n, siffer(fra), siffer(til)) for n, fra, til, *_ in KAPASITET_49}


@trenger_bygg
def test_eierskiftet_i_flata_teller_tillatelsene_i_ukefila():
    """Står et samlet eierskifte i «Denne uka i registrene», er antallet
    og de to eierne det ukefila flata lenker til, sier. Prøven leser den
    uka forsiden viser, så den holder når neste uke kommer; viser flata
    noe annet enn et eierskifte, har den ingenting å holde."""
    side = (NETTSTED / "index.html").read_text(encoding="utf-8")
    flate = re.search(r'<a href="/endringer/(\d{4}-\d{2})/">Denne uka i registrene</a></h3>'
                      r"\s*<p>(.*?)</p>", side, re.S)
    if not flate:
        pytest.skip("uka har ingen endring med navn, og flata står ikke")
    tekst = " ".join(html.unescape(re.sub(r"<[^>]+>", "", flate.group(2))).split())
    antall = re.match(r"(?:(\d+) tillatelser|Tillatelse \S+) .*gikk fra ", tekst)
    if not antall:
        pytest.skip(f"flata viser ikke et eierskifte med to navn: {tekst}")
    # BEGGE NAVNENE ER FELTMERKET, så porten holder dem mot registrene.
    navn = [html.unescape(n) for n in
            re.findall(r'data-felt="eier_navn">([^<]+)<', flate.group(2))]
    assert len(navn) == 2 and tekst.endswith(f"gikk fra {navn[0]} til {navn[1]}.")
    fil = NETTSTED / "endringer" / flate.group(1) / "endringer.json"
    rader = json.loads(fil.read_text(encoding="utf-8"))["hendelser"]
    skiftet = {r["gjelder"] for r in rader
               if r["felt"] == "eier_navn" and [r["fra"], r["til"]] == navn}
    assert len(skiftet) == int(antall.group(1) or 1)
