"""Generatoren for den publiserte nettsiden.

Testene her er av to slag, og skillet er det samme som i
`test_publiseringsvakt.py`:

  * De fleste prøver MARKUPEN og VILKÅRENE på en konstruert side. De
    kjører uten data og uten nett, som resten av suiten.

  * Ingen av dem prøver PORTEN. `conftest.py` peker `HAVBRUK_DATA_DIR`
    til en engangsmappe, så hvitelista er tom her, og en port bygget på
    den ville felt hver publisering. Porten er en kommando:
    `python nettsted.py`, exit 1 ved funn. Se
    `docs/beslutninger/2026-09-15-publiseringsvakten.md`.

Den viktigste testen er `test_ubelagt_kilde_kan_ikke_publiseres`.
`docs/LISENSKJEDE.md` sier at udokumentert lisens er UBELAGT og ikke
antatt greit; uten en test er den setningen en hensikt.
"""

import datetime as dt
import json
import re
from pathlib import Path

import polars as pl
import pytest

import beslutning
import kart
import nettsted
from core.contract import Source
import vesentlighet
import visningsord


def _visning(rader, kilde="akvakultur"):
    """Fiksturens (felt, verdi)-par til malens fire ledd.

    Prøvene skriver den RÅ forma — `("kapasitet", "8000.0")` — fordi det
    er den kilden leverer og den som er lesbar i en prøve. Omregningen
    gjøres her med `visningsord` selv, ikke med håndskrevne strenger: en
    fikstur som stavet «8 680» for hånd ville sagt grønt om
    tusenskillet byttet tegn.

    Fjerde ledd er «sist observert» — `observed_at` fra changeloggen.
    Tom her, som den er for et felt som ikke har endret seg i loggen.

    Femte ledd er fargeklassen, som gjør ::before-ruta synlig. Den
    regnes ut av `nettsted` selv, av samme grunn som de andre leddene:
    en fikstur som stavet «lys-gul» for hånd ville sagt grønt om
    utledningen endret seg.
    """
    return [(f, visningsord.felt(f), visningsord.verdi(f, v, kilde), "",
             nettsted.FARGE_KLASSE.get(
                 nettsted._fargekode(str(v).strip().lower()), ""))
            for f, v in rader]


def _endringsrader(rader):
    """Fiksturens rå endringsrader til den forma malene får.

    `etikett` er feltets, `fra`/`til` oversettes, og `felt` blir
    stående som kildens navn.

    `datoslag`/`datoord` sier HVA DATOEN ER — dagen vi hentet, eller
    uka raden handler om. Den utledes av kildens `partisjonering`, og
    fiksturen kaller `nettsted._endringsrad()` for å få den: en fikstur
    som satte ordet selv kunne sagt «Observert» om en `verden`-kilde
    uten at noe felte det."""
    return [nettsted._endringsrad(
        {"observed_at": r["dato"], "entity_id": r.get("entity_id", "31397"),
         "source": r["kilde"], "field": r["felt"],
         "old_value": r.get("fra", ""), "new_value": r.get("til", "")},
        r.get("loknr", "31397"))
        | {"gjelder": r.get("gjelder", "lokaliteten")}
        for r in rader]


def _stilark(undermappe: str) -> str:
    """Stilarkstien en side på `undermappe` ville fått.

    Regnes av `nettsted.stilsti()` framfor å skrives av: en fikstur med
    sin egen `"../../stil.css"` er en fikstur som sier grønt om koden
    har byttet hvordan stien bygges. Samme grunn som at
    `_po()` henter fargeklassen fra `FARGE_KLASSE`.
    """
    rot = Path("/ut")
    sti = rot / undermappe / "index.html" if undermappe else rot / "index.html"
    return nettsted.stilsti(sti, rot)


def _grunn(undermappe: str = "", **over) -> dict:
    """Nøklene `base.html.j2` krever, for en prøve som rendrer direkte.

    Speiler `nettsted._grunnkontekst()`. Den KAN ikke brukes her: den
    tar en `Felles`, og suiten har ingen data å bygge en av. Men de to
    skal kreve det samme, og `test_grunnkonteksten_dekker_grunnmalen`
    holder dem sammen — to steder som skal si det samme om hvilke
    nøkler malen trenger, er formen F6 og F7 hadde.
    """
    grunn = {
        "tittel": "T", "beskrivelse": "B", "jsonld": "{}",
        # Den kanoniske adressen, som `_grunnkontekst()` regner ut av
        # filstien. Se `nettsted.kanonisk_url()`.
        "kanonisk": "https://kystloggen.no/" + undermappe,
        "attribusjon": ["Kilde: Fiskeridirektoratet"],
        # Fraskrivelsen `_grunnkontekst()` utleder av attribusjonene.
        # Se `nettsted.fraskrivelse()`.
        "fraskrivelse": "Fiskeridirektoratet", "fraskrivelse_antall": 1,
        "basisurl": "https://kystloggen.no",
        "stilark": _stilark(undermappe),
        "bygget": "2026-09-20",
        "bygget_vist": "20. september 2026",
        "proveniens": "Data hentet 14. september 2026 kl. 04.00 UTC (uke 38).",
        "repo": "https://github.com/heinenordboe-cloud/havbruk-radar",
        "kontakt": "",
        "meny_aktiv": "",
        "feed": "",
        "feed_tittel": "",
        "main_klasse": "",
        "side_skript": "",
        # Det søkeindeksen trenger. Tomme her, som for 404-sida: en
        # prøve som rendrer én mal skal ikke måtte finne på en sidetype.
        "sidetype": "",
        "undertittel": "",
        "soketekst": "",
        # Kartverkets navn. Tom når siden ikke viser et kart — lisensen
        # krever navnet der produktet BRUKES. Se `nettsted.KARTVERKET`.
        "kartverket": nettsted.KARTVERKET,
        "kartverket_url": nettsted.KARTVERKET_URL,
    }
    grunn.update(over)
    return grunn


# ---- vilkårene --------------------------------------------------------

def test_attribusjonen_bygges_av_kildene_siden_bruker():
    """Ikke en fast bunntekst. En side som ikke viser lusetall skal ikke
    påstå at den inneholder data fra Mattilsynet."""
    bare_register = nettsted.attribusjon(["akvakultur"])
    assert bare_register == ["Kilde: Fiskeridirektoratet"]

    med_lus = nettsted.attribusjon(["akvakultur", "lusetall"])
    assert "Data levert av BarentsWatch" in med_lus
    assert any("Mattilsynet" in s for s in med_lus)


def test_begge_barentswatch_setningene_er_med():
    """Dataeierattribusjonen er ikke valgfri. Den trengs NETTOPP fordi vi
    henter fra BarentsWatch og ikke fra Mattilsynet — se
    docs/LISENSKJEDE.md merknad F."""
    setninger = nettsted.attribusjon(["lusetall"])
    assert setninger == [
        "Data levert av BarentsWatch",
        "Opplysninger om lakselus, rensefisk og medikamentbruk er hentet "
        "fra Mattilsynet.",
    ]


def test_attribusjonen_dedupliserer_med_rekkefolgen_intakt():
    """`eierskap` og `eierskap_historikk` krever de samme to setningene.
    Den som leser bunnteksten skal ikke lure på hvorfor det står to
    like."""
    setninger = nettsted.attribusjon(["eierskap", "eierskap_historikk"])
    assert len(setninger) == len(set(setninger)) == 2
    assert setninger[0] == "Kilde: Fiskeridirektoratet"


def test_ubelagt_kilde_kan_ikke_publiseres():
    """`ekspertgruppen` er UBELAGT: vilkåret er lett etter 14.09.2026 og
    ikke funnet. UBELAGT betyr «vi vet ikke», ikke «fritt».

    Dette er docs/beslutninger/2026-09-12-lisenskjeden.md utført i kode.
    Faller denne, kan en side publisere data vi ikke har hjemmel for å
    republisere, og den ville gjort det STILLE — en tom liste ville
    bare gitt en bunntekst uten den ene setningen."""
    with pytest.raises(nettsted.UbelagtKilde, match="ekspertgruppen"):
        nettsted.attribusjon(["akvakultur", "ekspertgruppen"])


def test_ukjent_kilde_stoppes_ogsaa():
    """Et kildenavn ingen Source skriver under er samme sak som en
    UBELAGT: ingen har sagt hva vilkåret er."""
    with pytest.raises(nettsted.UbelagtKilde, match="nykilde"):
        nettsted.attribusjon(["nykilde"])


def test_hver_kilde_med_utgiver_har_ogsaa_attribusjon():
    """Vaktposten mot en halvferdig rad: en kilde med attribusjon men
    uten utgiver er greit (Lovdata bærer utgiveren i setningen), men en
    utgiver uten attribusjon er en rad noen har begynt på."""
    indeks = nettsted.kildevilkaar()
    for kilde in nettsted.UTGIVER:
        assert kilde in indeks, kilde
        assert indeks[kilde], f"{kilde} har utgiver men ingen setning"


def test_attribusjonen_kommer_fra_kilden_og_ikke_fra_nettsted():
    """Flyttingen 16.09.2026, håndhevet.

    Sto lista i `nettsted.py` igjen, ville en ny kilde kunne legges til
    uten at attribusjonen fulgte med — og den manglende setningen ville
    vist seg først den dagen noen publiserte. Se
    docs/beslutninger/2026-09-16-attribusjon-folger-kilden.md."""
    from core import registry
    from core.contract import erklaert_attribusjon

    kilder = {k.name: k for k in registry.discover()}
    assert erklaert_attribusjon(kilder["lusetall"]) == tuple(
        nettsted.attribusjon(["lusetall"]))
    assert not hasattr(nettsted, "KILDEVILKAAR"), (
        "tabellen er flyttet til Source.attribusjon — to lister som skal si "
        "det samme er formen F6 og F7 hadde")


def test_alias_arver_kildens_attribusjon():
    """`eierskap_historikk` skrives av `sources/eierskap.py` under et
    eget navn. Uten `skriver_ogsaa` slår navnet opp til ingenting, og
    ingenting leses som UBELAGT — altså en side som nekter å bygge av
    feil grunn."""
    indeks = nettsted.kildevilkaar()
    assert indeks["eierskap_historikk"] == indeks["eierskap"]


# ---- markupen ---------------------------------------------------------

def _uke_raa(**overstyr) -> dict:
    """Én uke slik `_lusserie()` returnerer den: kildens egne verdier.

    `True`/`False` og ikke `ja`/`nei`, tom streng og ikke «–». Skillet
    er hele grunnen til at `til_visning()` finnes — CSV-en bærer det
    kilden sa, HTML-en det et menneske leser."""
    uke = {
        "dato": "2026-08-10", "iso_aar": "2026", "iso_uke": "33",
        "voksne_hunnlus": "0.0045454544", "lus_er_rapportert": "True",
        "har_laksefisk": "True", "brakklagt": "False",
        "har_medikamentell_behandling": "False",
        "har_mekanisk_fjerning": "False", "har_rensefisk": "False",
        # `LUSEUNIVERS`: `_lusserie()` bærer dem, og kilden sender dem for
        # hver lokalitet hver uke (MÅLT 26.11.2026). Uten dem var uka
        # utenfor tellingen, og tilstanden ville ikke vist lakselus.
        "er_landbasert": "False", "er_slaktemerd": "False",
    }
    uke.update(overstyr)
    return uke


# Filnavnene `_side()` bruker. Uke 34 er fiksturens nyeste lusetallsuke.
_XLSX = "kystloggen-lusetall-31397-2026-34.xlsx"
_ZIP = "kystloggen-lusetall-31397-2026-34.zip"


def _side(_maaler=None, **overstyr) -> str:
    """En rendret lokalitetsside av konstruerte data.

    Konstruerte og ikke ekte: suiten skal aldri lese datarepoet. Formen
    er den `bygg_lokalitet()` returnerer, og avviker den, feller
    `test_malen_krever_alle_feltene_bygg_lokalitet_lager` det.
    """
    lok = {
        "loknr": "31397", "navn": "OTERNESET", "kommune": "HARSTAD",
        "fylke": "TROMS", "po_kode": "10", "po_navn": "Andøya til Senja",
        "breddegrad": "68.9288", "lengdegrad": "16.701367",
        "akva_dato": "2026-09-14", "eierskap_dato": "2026-09-14",
        "register": [("navn", "OTERNESET"), ("kapasitet", "8000.0"),
                     # Fargefeltet er med fordi ruta foran verdien har
                     # sin egen regel — se
                     # `test_fargeruta_i_registertabellen_har_fyll`.
                     ("prodomraade_status", "gul")],
        # `_visning()` under gjør de to leddene til fire: feltnavn,
        # etikett, oversatt verdi og «sist observert».
        "tillatelser": [{
            "nr": "T-D-0009", "eier_navn": "SALMAR OPPDRETT AS",
            "eier_felt": "eier_navn",
            "eier_orgnr": "928957489",
            # Ordet tabellen viser, og registerets etikett i lista under
            # (R1c, 03.12.2026). Se `nettsted._tillatelsestype()`.
            "type": "kommersiell, matfisk", "type_kode": "KOMM-MATF",
            "kapasitet": "1022.0", "kapasitet_enhet": "TN",
            "tildelt_dato": "2004-09-29", "tildelt_navn": "SALMAR NORD AS",
            "tildelt_orgnr": "928957489",
        }],
        "tillatelseskoder": [{"kode": "KOMM-MATF",
                              "ord": "kommersiell, matfisk"}],
        # Standarden er ENIGE kilder: alle tillatelser akvakultur oppgir
        # er gjort rede for i eierskap. Testene under overstyrer.
        "tillatelser_oppgitt": 1,
        "tillatelser_uten_eier": 0,
        "tillatelser_null_kapasitet": 0,
        "eier_ukjent": nettsted.EIER_UKJENT,
        "overforinger": [{
            "dato": "2018-03-13", "tillatelse": "T-D-0009",
            "mottaker_navn": "SALMAR FARMING AS",
            "mottaker_orgnr": "966840528", "rekkefolge": "1",
        }],
        # RÅSERIEN, slik `_lusserie()` gir den: kildens egne verdier og
        # tom streng for fravær. `lus` er den samme raden kjørt gjennom
        # `til_visning()`, og at de to bygges av SAMME liste her er
        # poenget — CSV-en og tabellen kan ikke bli uenige.
        "lus_serie": [_uke_raa()],
        "lus": nettsted.til_visning([_uke_raa()]),
        # Kolonnene som er døde hos kilden i radene tabellen viser. Uka
        # i fiksturen er etter begge datoene i `dodt_fra`.
        "lus_dode": nettsted.dode_kolonner([_uke_raa()]),
        "lus_fra": "2012-01-02", "lus_til": "2026-08-17",
        "lus_uker": 764, "lus_uten_tall": 207, "lus_med_tall": 557,
        "lusetall_snapshots": 765, "lus_siste_uke": "2026-08-17",
        "lus_mangler": [], "lus_mangler_tekst": "",
        "lus_fravaer": "",
        "xlsx_filnavn": _XLSX,
        "zip_filnavn": _ZIP,
        "endringer": [{
            "dato": "2026-08-31", "gjelder": "lokaliteten",
            "kilde": "akvakultur", "felt": "tillatelser_antall",
            "fra": "11", "til": "10",
        }],
        "maaleserie_rader": 1284,
        "dekning_fra": [{"kilde": "akvakultur", "fra": "2026-08-17"}],

        # ---- overskriften ----
        "tittelnavn": "Oterneset",
        "akva_hentet": "2026-09-14T04:00:00+00:00",
        "status": "gul", "status_klasse": "lys-gul",
        "arter": "laks", "klareringstype": "permanent",
        "vanntype": "saltvann", "plassering": "i sjø",
        "kapasitet": "8 000 tonn", "kapasitet_midlertidig": "8 000 tonn",
        # Én tillatelse på 1 022 tonn, se `tillatelser` over.
        "kapasitet_tillatelser": "1 022 tonn", "kapasitet_tillatelser_antall": 1,
        "kapasitet_tillatelser_deler": [
            {"enhet": "TN", "vist": "1 022 tonn", "antall": 1}],
        "kapasitet_tillatelser_uten": 0, "kapasitet_tillatelser_i_alt": 1,
        "samme_posisjon": [],
        "selskap": {"navn": "SALMAR OPPDRETT AS", "orgnr": "928957489",
                    "url": "/selskap/928957489/", "siden": "2022-12-30",
                    "antall": 1, "flere": 0, "personform": False},
        "lusegraf": None,
        "posisjonskart": kart.posisjonskart("68.9288", "16.701367"),
        "biolag": nettsted._biolagstripe(
            [{"dato": "2026-09-15", "har_fisk": "Ja",
              "arter_tilstede": "Laks", "antall_arter": "1",
              "siste_rapport": "2026-08-31", "lokalitet_status": "AKTIV"}],
            ["2026-09-15"]),
        "bevis": [{"kilde": "akvakultur", "navn": "Akvakulturregisteret",
                   "kort": "Fiskeridir.", "dato": "2026-09-14", "uke": False,
                   "hentet": "2026-09-14",
                   "sha256": "efe1c0884c4e39d20b7d775a363d" + "0" * 36,
                   "sha256_vist": nettsted._hash_vist(
                       "efe1c0884c4e39d20b7d775a363d" + "0" * 36),
                   "stempel": "komplett", "manifest": "2026-09-15"}],
        "siter": {"url": "https://kystloggen.no/lokalitet/31397/",
                  "uke": "uke 38, 2026", "dato": "14. september 2026",
                  "aar": "2026", "sjekksum": "efe1c0884c4e39d20b7d775a363d"},
    }
    lok.update(overstyr)
    # DE TO HISTORIKKENE regnes av de samme listene siden viser, ikke
    # skrives ved siden av dem. Et `overstyr` som bytter endringene skal
    # bytte tidsaksen med dem — to felter som beskriver det samme og kan
    # sies hver for seg, er formen F6 og F7 hadde.
    lok.setdefault("observert", nettsted._observert_historikk(
        _endringsrader(lok["endringer"]), lok["dekning_fra"], None))
    lok.setdefault("oppgitt", nettsted._oppgitt_historikk(
        {"forste_klarering": "2010-11-10T23:00:00Z"},
        lok["tillatelser"], lok["overforinger"],
        enhetsstatus=lok.pop("_enhetsstatus", None)))
    lok.setdefault("oppgitt_brreg", nettsted._oppgitt_brreg(lok["oppgitt"]))
    # GRAFEN REGNES AV `lus_serie`, ikke skrevet inn ved siden av. Et
    # `overstyr` som bytter serien skal bytte grafen med den — to
    # felter som beskriver samme uker og kan sies hver for seg, er
    # formen på F6 og F7.
    lok.setdefault("lusegraf", nettsted.lusegraf(lok["lus_serie"]))
    # SYKLUSSTRIPA OG DEN KORTE GRAFEN kommer fra tidsaksen, og suiten
    # leser ikke datarepoet: uten dem er siden som for en lokalitet
    # tidsaksen ikke har. Prøvene for stripa sender dem inn
    # (tests/test_syklusstripe.py).
    lok.setdefault("stripe", None)
    lok.setdefault("kortgraf", None)
    lok.setdefault("kortgraf_uker", nettsted.KORTGRAF_UKER)
    lok.setdefault("lusperioder", nettsted.produksjonsperioder(
        lok["lus_serie"],
        lok["lus_serie"][-1]["dato"] if lok["lus_serie"] else ""))
    # PÅSTANDENE OG OPPSUMMERINGEN regnes av det samme, av samme grunn —
    # påstandene først, fordi oppsummeringen er satt sammen av dem.
    lok.setdefault("lus_mangler_kort", nettsted.manglende_kort(lok["lus_mangler"]))
    lok.setdefault("fisk_mot_lus", nettsted.fisk_mot_lus(lok))
    lok.setdefault("paastander", nettsted.lokalitetspaastander(lok))
    lok.setdefault("referanse", nettsted.referansedato(lok))
    lok.setdefault("sammendrag", nettsted.lokalitetssammendrag(lok))
    # Ikke i Mattilsynets liste over søknader om unntaksvekst.
    lok.setdefault("unntak", None)
    # Kvalitetsrapporten teller den samme dicten som malen får.
    if _maaler is not None:
        _maaler.lokalitet(lok)
    lok["register"] = _visning(lok["register"])
    lok["endringer"] = _endringsrader(lok["endringer"])
    for t_ in lok["tillatelser"]:
        if "kapasitet_enhet" in t_:
            t_["kapasitet"] = visningsord.maalt(t_.pop("kapasitet"),
                                                t_.pop("kapasitet_enhet"))
    return nettsted._miljo().get_template("lokalitet.html.j2").render(
        lok=lok,
        **_grunn("lokalitet/31397", bygget="2026-09-16",
                 jsonld=nettsted.jsonld(lok),
                 attribusjon=nettsted.attribusjon(nettsted.SIDENS_KILDER)),
    )


def test_malen_krever_alle_feltene_bygg_lokalitet_lager():
    """`StrictUndefined` gjør en manglende nøkkel til en FEIL i stedet
    for en tom celle. En side med et manglende tall ser riktig ut, og
    det er den feilen som er dyrest å oppdage sent."""
    from jinja2 import UndefinedError

    # Hele lok-dicten mangler nesten alt: malen skal stoppe, ikke rendre
    # en side full av tomme celler.
    with pytest.raises(UndefinedError):
        nettsted._miljo().get_template("lokalitet.html.j2").render(
            lok={"loknr": "1"},
            **_grunn("lokalitet/31397", bygget="2026-09-16", attribusjon=[]))

    # Og på radnivå, som er der det ville gjort minst støy: en uke uten
    # `voksne_hunnlus` skal felle malen og ikke gi en tom celle. Det er
    # nettopp denne som fanget at 207 av OTERNESETs 764 uker ikke har
    # feltet i det hele tatt.
    mangler = {k: v for k, v in nettsted.til_visning([_uke_raa()])[0].items()
               if k != "voksne_hunnlus"}
    with pytest.raises(UndefinedError):
        _side(lus=[mangler])


ANKERE = {
    "akvakultur-register",
    "eierskap-tillatelser",
    "eierskap_historikk-overforinger",
    "lusetall-uke",
    "endringer-register",
    # Fra 22.09.2026: biomasselaget, altså om det står fisk på
    # lokaliteten. `<kilde>-<hva>`, som de andre.
    "biomasselag-uke",
}


def test_hvert_anker_finnes_fortsatt_paa_sida():
    """Ankerne er kontrakten mot enhver som siterer siden. De er utledet
    av kildenavnet og feltvokabularet — ikke av rekkefølgen på siden og
    ikke av overskriftsteksten. Se
    docs/beslutninger/2026-09-16-url-struktur.md.

    PRØVEN SPØR OM `id`, IKKE OM `<table id>`. Fra 22.09.2026 er
    `#endringer-register` en `<section>` med en loddrett tidsakse og
    ikke en tabell — endringene er de samme, formen er ny. Ankeret er
    en URL, og en designrunde flytter ikke en adresse: hadde prøven
    fortsatt krevd en `<table>`, ville den tvunget fram enten en tabell
    ingen ville ha, eller et nytt ankernavn som brøt hver eksisterende
    lenke.

    Endres ett av navnene under, er det en brutt lenke for alle som har
    lenket dit. Denne testen er stedet man møter det."""
    html = _side()
    ider = set(re.findall(r'<(?:table|section)\b[^>]*?\bid="([^"]+)"', html))
    mangler = ANKERE - ider
    assert not mangler, f"ankere som ikke finnes lenger: {sorted(mangler)}"


def test_hver_tabell_har_en_id():
    """Markupkontraktens punkt 3, håndhevet på det RENDREDE utputtet.
    `test_markupkontrakt` leser malene; denne ser hva som faktisk kom
    ut."""
    for m in re.finditer(r"<table\b([^>]*)>", _side()):
        assert 'id="' in m.group(1), m.group(0)


def test_ankerne_er_ascii_og_smaa_bokstaver():
    """`#produksjonsområde` er lovlig i en URL, men blir prosentkodet når
    den kopieres, og den strengen overlever ikke å bli limt inn i en
    e-post og ut igjen."""
    for anker in ANKERE:
        assert anker.isascii(), anker
        assert anker == anker.lower(), anker
        assert " " not in anker, anker


def test_ingen_tabell_har_et_posisjonsanker():
    """`#tabell-3` fortsetter å FUNGERE når noen setter inn en tabell
    foran den — den peker bare på noe annet. En lenke som går til feil
    sted er verre enn en som er død, fordi ingen får vite det."""
    for anker in ANKERE:
        assert not re.fullmatch(r"(tabell|seksjon|del)-\d+", anker), anker


def test_semantisk_tabell():
    html = _side()
    for tabell in re.findall(r"<table id=.*?</table>", html, re.S):
        # NAVNET KAN KOMME TO VEIER. Fra 24.09.2026 står bildeteksten i
        # en `<p>` FØR scrollramma, og tabellen peker på den med
        # `aria-labelledby` — inne i tabellen rullet teksten ut av
        # skjermen sammen med tabellen ved 390px. Kravet er at tabellen
        # HAR et navn.
        assert "<caption" in tabell or "aria-labelledby" in tabell
        assert "<thead>" in tabell and "<tbody>" in tabell
        assert 'scope="col"' in tabell

    # Og navnet skal peke på noe som finnes.
    for pekt in re.findall(r'<table id="[^"]+" aria-labelledby="([^"]+)"', html):
        assert f'id="{pekt}"' in html, pekt


def test_datoer_er_time_elementer():
    """En dato i løpende tekst er en streng. En i `<time datetime>` er en
    dato en maskin kan lese — og en leser kan kopiere uten å gjette
    formatet."""
    html = _side()
    # ISO står bare i `datetime` (R1a, 26.11.2026), også i lusetabellen
    # fra 16c: se visningsord, datoregelen.
    assert '<time datetime="2026-08-10">10.08.2026</time>' in html
    assert ">2026-08-10<" not in html
    assert '<time datetime="2018-03-13">13.03.2018</time>' in html


def test_javascript_er_en_forbedring_og_ikke_en_avhengighet():
    """Regelen er ikke «ingen JavaScript» — den er at TALLENE SKAL STÅ I
    KILDEKODEN. En side som tegnes av et skript kan ikke siteres, ikke
    arkiveres av Wayback, og ikke leses av noen som har slått det av.

    Fra 22.09.2026 har nettstedet ett skript, og det legger ikke til én
    verdi: kopierknappen, søket i et område og filteret på
    endringssiden. Alle tre har en variant som virker uten. Prøven
    håndhever formen skriptet må ha — én egen fil, hostet av oss, med
    `defer`, og ingen innebygd kode noe sted."""
    html = _side()
    skript = re.findall(r"<script[^>]*>", html)
    assert skript == ['<script type="application/ld+json">',
                      '<script src="/kystloggen.js" defer>'], skript

    # INGEN INNEBYGD KODE. En `<script>` med kropp (utenom JSON-LD-en)
    # ville vært kode ingen kan pinne en sha256 på, og den ville kjørt
    # før `defer`-fila.
    innebygd = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>",
                          html, re.S)
    assert len(innebygd) == 1, "bare JSON-LD-en skal være innebygd"

    # INGEN HENDELSESATTRIBUTTER. `onclick` i markupen er kode som ikke
    # kan slås av og ikke kan granskes som en fil.
    for attributt in ("onclick", "onload", "onchange", "oninput",
                      "onsubmit", "onerror"):
        assert attributt not in html.lower(), attributt

    # INGEN TREDJEPART. Skriptet er vårt, på vår adresse.
    assert 'src="/kystloggen.js"' in html
    assert "//" not in html.split('src="')[1].split('"')[0]


def test_tallene_staar_i_kildekoden():
    html = _side()
    assert "0.0045454544" in html          # lusetallet, kildens egen verdi
    assert "928957489" in html             # eierens orgnr
    # Endringen fra/til. Står i den loddrette tidsaksen fra 22.09.2026,
    # ikke i en tabellcelle — men de står, og det er kravet.
    assert ">11</span>" in html and ">10</span>" in html


def test_attribusjonen_staar_i_den_genererte_html_en():
    """Kravet er synlighet for den som LESER, ikke for den som kjører.
    En setning i en docstring er ikke attribusjon."""
    html = _side()
    assert "Data levert av BarentsWatch" in html
    assert ("Opplysninger om lakselus, rensefisk og medikamentbruk er "
            "hentet fra Mattilsynet.") in html
    assert "Kilde: Fiskeridirektoratet" in html
    assert "Brønnøysundregistrene" in html


def test_barentswatch_attribusjonen_er_en_lenke_til_barentswatch():
    """Vilkårene: «skal derfor merkes med følgende tekst og lenkes til
    BarentsWatch om mulig». De andre setningene står som tekst."""
    html = _side()
    assert ('<a href="https://www.barentswatch.no/">Data levert av '
            'BarentsWatch</a>') in html
    assert "<li>Kilde: Fiskeridirektoratet</li>" in " ".join(html.split())


# ---- JSON-LD ----------------------------------------------------------

def _jsonld_av(html: str) -> dict:
    m = re.search(r'<script type="application/ld\+json">(.*?)</script>',
                  html, re.S)
    assert m, "ingen JSON-LD i <head>"
    return json.loads(m.group(1))


def test_jsonld_er_gyldig_json_og_ikke_html_escapet():
    """Regresjonstesten for en MÅLT feil, 16.09.2026.

    Første utkast skrev `{{ jsonld }}` med autoescaping på, og hvert
    anførselstegn ble `&#34;`. Innholdet i en `<script>` er raw text i
    HTML — entiteter dekodes ikke der — så JSON-LD-en var ugyldig for
    enhver parser. Siden så helt riktig ut i nettleseren, fordi
    ingenting av dette vises."""
    raa = re.search(r'<script type="application/ld\+json">(.*?)</script>',
                    _side(), re.S).group(1)
    assert "&#34;" not in raa and "&amp;" not in raa
    assert json.loads(raa)["@type"] == "Dataset"


def test_jsonld_kan_ikke_bryte_ut_av_script_taggen():
    """Og den andre halvdelen: `|safe` alene ville vært et hull.
    `json.dumps` escaper ikke `<`, så et navn med `</script>` i ville
    avsluttet taggen. `\\u003c` er gyldig JSON og betyr fortsatt `<`,
    men HTML-parseren ser ingen tagg."""
    html = _side(navn="OTER</script><img onerror=x>NESET")
    raa = re.search(r'<script type="application/ld\+json">(.*?)</script>',
                    html, re.S).group(1)
    assert "</script>" not in raa
    assert "\\u003c" in raa
    assert json.loads(raa)["name"].startswith("Lokalitet 31397 OTER</script>")


def test_jsonld_toppnivaa_har_url_og_lisens_til_gjenbruk(monkeypatch):
    """Search Console, 12.10.2026: `url` og `license` manglet på hvert
    Dataset. Domenet er avgjort, og toppnivåets lisens peker til
    /om/#gjenbruk og ikke til én lisens — kildene har hver sin
    lisensgiver."""
    monkeypatch.delenv("HAVBRUK_BASEURL", raising=False)
    d = _jsonld_av(_side())
    assert d["url"] == "https://kystloggen.no/lokalitet/31397/"
    assert d["license"] == "https://kystloggen.no/om/#gjenbruk"
    assert d["identifier"]["value"] == "31397"
    assert "siteNr" in d["identifier"]["propertyID"]


def test_jsonld_oppgir_lisensversjon_bare_der_den_er_belagt():
    """Fiskeridirektoratets lisensside lenker «lisensen som våre data er
    underlagt» til NLOD 1.0 — MÅLT 04.11.2026 i
    `vilkar-fiskeridir/2026-11-02.bin.gz` (rødt lag F3). Fram til da sto
    eierskap med 2.0, en versjon Fiskeridirektoratet ikke har oppgitt.
    Eierskapet har to lisensgivere, som i docs/LISENSKJEDE.md: 1.0 for
    tillatelsene, 2.0 for Brønnøysunds organisasjonsformer."""
    d = _jsonld_av(_side())
    per_kilde = {k["name"]: k for k in d["isBasedOn"]}
    assert per_kilde["akvakultur"]["license"] == "https://data.norge.no/nlod/no/1.0"
    assert per_kilde["eierskap"]["license"] == [
        "https://data.norge.no/nlod/no/1.0", "https://data.norge.no/nlod/no/2.0"]
    assert per_kilde["eierskap_historikk"]["license"] == \
        per_kilde["eierskap"]["license"]
    assert per_kilde["lusetall"]["license"] == nettsted.LISENSSIDE["lusetall"]


def test_creditText_bærer_hele_attribusjonen():
    """Rødt lag F14: bare første setning sto i tvillingen."""
    d = _jsonld_av(_side())
    per_kilde = {k["name"]: k for k in d["isBasedOn"]}
    assert per_kilde["lusetall"]["creditText"] == (
        "Data levert av BarentsWatch. Opplysninger om lakselus, rensefisk og "
        "medikamentbruk er hentet fra Mattilsynet.")
    assert "Brønnøysundregistrene" in per_kilde["eierskap"]["creditText"]
    assert per_kilde["eierskap"]["creditText"].startswith(
        "Kilde: Fiskeridirektoratet. ")


def test_jsonld_har_en_kilde_per_kilde_siden_bruker():
    """Kildene SIDEN viser (`lokalitetskilder`), ikke en fast liste: en
    side med biomasselaget og lusegrensa har dem i `isBasedOn` (rødt lag
    F13)."""
    lok_side = _side()
    d = _jsonld_av(lok_side)
    navn = [k["name"] for k in d["isBasedOn"]]
    assert navn[:len(nettsted.SIDENS_KILDER)] == list(nettsted.SIDENS_KILDER)
    assert set(navn) - set(nettsted.SIDENS_KILDER) <= set(
        nettsted.LOKALITET_KAN_VISE)
    assert "biomasselag" in navn, "fiksturen viser «Fisk til stede»"


# ---- merkekonvensjonen ------------------------------------------------

def test_navn_er_merket_slik_publiseringsvakten_kan_se_dem():
    """Avtalen med `publiseringsvakt.navn_i()`: vakten ser bare navn en
    generator har MERKET. Det sto som et åpent punkt i beslutningen
    15.09 — konvensjonen måtte bestemmes FØR generatoren ble skrevet.

    Faller denne, er vakten blind for navnene på siden uten at noe annet
    endrer seg, og `ukjent_navn`-prøven blir en prøve som alltid sier
    ja."""
    import publiseringsvakt as vakt

    # NAVNENE STÅR I MENNESKELIG FORM på siden fra 08.10.2026 —
    # «Salmar Oppdrett AS» — og vakten slår dem opp i sitt eget
    # nøkkelalfabet (`navnenoekkel()`), der store og små bokstaver er det
    # samme. Prøven spør derfor i det alfabetet: at vakten SER navnet, og
    # at det den ser, er nøkkelen til kildens versalnavn.
    funnet = {vakt.navnenoekkel(n) for n in vakt.navn_i(_side())}
    assert vakt.navnenoekkel("SALMAR OPPDRETT AS") in funnet
    assert vakt.navnenoekkel("SALMAR NORD AS") in funnet
    assert vakt.navnenoekkel("SALMAR FARMING AS") in funnet


def test_lokalitetsnavnet_er_merket():
    assert "<span data-navn>" in _side()


def test_endringstabellen_merker_verdicellene_med_feltnavnet():
    """Fra- og til-cellene bærer changeloggens `old_value`/`new_value`,
    altså verdier fra ELDRE snapshots enn dem hvitelista er bygget av.

    MÅLT 18.09.2026: 24 navneverdier sto i disse cellene uten at
    `ukjent_navn` kunne se én av dem, fordi cellene var umerkede. En
    statisk klasse duger ikke — samme `<td>` bærer `siste_rapport` i én
    rad og `eier_navn` i neste — så merkingen er radens felt.
    """
    import publiseringsvakt as vakt

    side = _side(endringer=[{
        "dato": "2026-09-17", "gjelder": "tillatelse N-T-0001",
        "kilde": "eierskap", "felt": "eier_navn",
        "fra": "TESTVIK OG STRAUM DA", "til": "TESTLAKS AS",
    }])
    # Navneregelen (R1a): selskapsnavn på sida, kildens versaler i
    # nedlastingene. Vakten sammenligner med `casefold()`.
    assert ("eier_navn", "Testvik og Straum DA") in vakt.felt_verdier(side)
    assert ("eier_navn", "Testlaks AS") in vakt.felt_verdier(side)


def test_registertabellen_merker_verdicellene_med_feltnavnet():
    import publiseringsvakt as vakt

    side = _side(register=[("navn", "OTERNESET"), ("kapasitet", "8000.0")])
    # PAR og ikke dict: samme feltnavn kan stå i to tabeller med hver sin
    # betydning. Fra 19.09.2026 bærer både registertabellen og
    # eierskapstabellen `data-felt="kapasitet"` — lokalitetens kapasitet
    # og tillatelsens — og begge er riktige, for begge kildene kaller
    # feltet det. En dict her ville skjult den ene bak den andre.
    merket = vakt.felt_verdier(side)

    # NAVNET står i tittelform, som overalt på sida (R1a, 26.11.2026).
    # Vakten sammenligner navneverdien mot hvitelista med `casefold()`,
    # så formen finner seg selv der; `visningsord` endrer bare store og
    # små bokstaver i NAVNEFELT — håndhevet av
    # `test_navnefelt_oversettes_aldri`.
    assert ("navn", "Oterneset") in merket

    # KAPASITETEN er formatert, og vakten ser det som STÅR PÅ SIDA. Fram
    # til 20.09.2026 sto «8000.0» der. At prøven leser «8 000» nå er
    # riktig vei: merkingen skal peke på verdien leseren ser, ikke på en
    # verdi som bare finnes i parquet-fila.
    assert ("kapasitet", visningsord.verdi("kapasitet", "8000.0")) in merket


def test_et_navn_i_endringstabellen_felles_av_porten(tmp_path):
    """Hele veien, av den rendrede sida: et personformnavn i en
    changelog-verdi skal bli et funn, og det skal IKKE bli et funn hvis
    merkingen fjernes. Det andre leddet er poenget — uten det måler
    testen at porten fyrer, ikke at merkingen er grunnen.
    """
    import re

    import publiseringsvakt as vakt

    side = _side(endringer=[{
        "dato": "2026-09-17", "gjelder": "tillatelse N-T-0001",
        "kilde": "eierskap", "felt": "eier_navn",
        "fra": "TESTVIK OG STRAUM DA", "til": "TESTLAKS AS",
    }])
    # Hvitelista som om alt annet på sida var gjort rede for.
    navn_ok = {n for _f, n in vakt.felt_verdier(side)} | set(vakt.navn_i(side))
    # Etter `casefold()`, slik vakten sammenligner: sida viser navnet i
    # selskapsform (R1a), og den formen skal heller ikke være gjort rede for.
    navn_ok = {n for n in navn_ok if n.casefold() != "testvik og straum da"}
    orgnr_ok = set(vakt.NI_SIFFER.findall(side))

    # TO funn fra 19.09.2026, og det er en SKJERPING: `DA` er målt
    # tvetydig i dataene — 748 rader `kapasitet_enhet` er dekar — så
    # tekstprøven fyrer ikke på endelsen. Men `DA` som siste ord i en
    # celle merket `data-felt="eier_navn"` er delt ansvar, og merkingen
    # sier hvilket av de to det er. Fram til 19.09 meldte denne bare
    # `ukjent_navn`.
    funn = vakt.gransk_tekst(side, orgnr_ok, navn_ok, fil="index.html",
                             tvetydige={"DA"})
    assert sorted(f.slag for f in funn) == ["personform", "ukjent_navn"]

    # Og personform-funnet er ATTRIBUERT, altså kvitterbart: nøkkelen er
    # feltet og verdien, ikke slaget.
    pf = [f for f in funn if f.slag == "personform"][0]
    assert pf.noekkel.startswith("eier_navn/")
    assert "TESTVIK" not in str(pf)

    # Andre halvdel, og poenget: uten merkingen ser porten ingenting.
    # Begge funnene forsvinner, ikke bare det ene.
    umerket = re.sub(r'\s*data-felt="[^"]*"', "", side)
    assert vakt.gransk_tekst(umerket, orgnr_ok, navn_ok,
                             tvetydige={"DA"}) == []


# ---- eierskap_historikk vises IKKE i endringstabellen ------------------

def test_eierskap_historikk_er_uttrykkelig_utelatt():
    """En tilsiktet utelatelse som ser ut som en feil blir rettet.

    Fram til 18.09.2026 sto kilden i filteret og var DØD KODE: MÅLT har
    30 104 av 30 104 rader `entity_id` på formen `F-A-0034|2007000034`,
    så `entity_id in tillatelser` kunne treffe 0. Å «rette» det er en
    publiseringsbeslutning og ikke en opprydding — to av radene bærer
    navnet på et DA i sektor 2300, og lesedøra kan ikke se dem.

    Faller denne, er valget endret — og da skal beslutningen endres med
    den. Se docs/beslutninger/2026-09-18-changeloggens-persondata-ligger-stille.md
    """
    assert "eierskap_historikk" in nettsted.ENDRINGER_UTELATT
    assert "eierskap_historikk" not in nettsted.ENDRINGER_VIA_TILLATELSE
    assert not (nettsted.ENDRINGER_UTELATT & nettsted.ENDRINGER_VIA_TILLATELSE)


def test_utelatt_kilde_naar_ikke_endringstabellen():
    """Oppførselen, ikke bare konstanten: en rad fra den utelatte kilden
    på en tillatelse vi VISER, skal ikke bli en tabellrad."""
    from types import SimpleNamespace

    def rad(kilde):
        return {"entity_id": "N-T-0001", "source": kilde,
                "field": "mottaker_navn", "old_value": "", "new_value": "X",
                "observed_at": "2026-09-17", "change_type": "ny"}

    felles = SimpleNamespace(
        registerendringer={"N-T-0001": [rad("eierskap"),
                                        rad("eierskap_historikk")]},
        maaleserierader={}, sist_endret={})
    rader, _, _ = nettsted._endringer_av_indeks("10001", ["N-T-0001"], felles)
    assert [r["kilde"] for r in rader] == ["eierskap"]


# ---- rendringen av fravær ---------------------------------------------

def test_manglende_lusetall_er_ikke_null():
    """«gikk til null» og «sluttet å rapportere» betyr helt forskjellige
    ting. Målt på OTERNESET: 207 av 764 uker har ingen
    `voksne_hunnlus`-rad, og i alle 207 er `lus_er_rapportert` False.

    En 0 i cellen ville vært en påstand kilden ikke har gjort; en tom
    celle ville latt leseren gjette."""
    assert nettsted.INGEN_VERDI not in ("0", "", None)

    # Gjennom `til_visning()` og ikke med ferdigrendrede verdier: det er
    # oversettelsen som skal prøves, ikke om malen kan skrive ut en
    # streng den fikk servert.
    brakklagt = _uke_raa(voksne_hunnlus="", lus_er_rapportert="False",
                         brakklagt="True")
    html = _side(lus_serie=[brakklagt],
                 lus=nettsted.til_visning([brakklagt]))

    # Cellen finnes via MERKINGEN og ikke via en attributtstreng: hvilke
    # klasser en celle har er fritt (se docs/beslutninger/
    # 2026-09-19-markup-er-en-kontrakt.md), og en test som låste
    # `class="tall"` ville felt neste designrunde uten grunn.
    import publiseringsvakt as vakt

    merket = vakt.felt_verdier(html)
    assert ("voksne_hunnlus", nettsted.INGEN_VERDI) in merket
    assert ("voksne_hunnlus", "0") not in merket
    # Og raden bærer fortsatt det som GJØR fraværet lesbart.
    assert ("lus_er_rapportert", "nei") in merket


def test_janei_har_ingen_standardverdi():
    """«nei» og «–» er ikke det samme, og kartet har derfor ingen
    fallback: en verdi kilden ikke har sendt skal ikke bli til «nei»."""
    assert nettsted.JANEI == {"True": "ja", "False": "nei"}
    assert nettsted.JANEI.get("kanskje") is None


# ---- batchen: 1782 sider, og de to veiene til samme side --------------
#
# `bygg_lokalitet()` er skrevet for ÉN side og leser da alt selv. Målt
# 17.09.2026 koster ett kall 9,06 s — 6,4 s changelog, 2,6 s alle 764
# lusetallsnapshots — og naivt over 1782 sider er det 4,5 timer.
#
# `les_felles()` gjør de samme lesingene én gang. Det er forskjellen på
# en byggejobb som kan kjøre og en som ikke kan, og den er bare trygg så
# lenge de to veiene gir NØYAKTIG samme side.


@pytest.fixture
def datamappe(tmp_path, monkeypatch):
    """Et lite, ekte snapshotsett: to lokaliteter, én med lusetall.

    Bygget av `snapshot.write()` og ikke av håndskrevne parquet-filer:
    da går dataene gjennom den samme døra og de samme vaktene som i
    drift, og testen måler generatoren framfor sin egen fikstur.
    """
    from core import snapshot as snap
    from core.contract import Observation

    rot = tmp_path / "raw"
    rot.mkdir()
    monkeypatch.setattr(snap, "RAW_DIR", rot)

    def obs(eid, felt, verdi, kilde, dato, navn=""):
        return Observation(entity_id=eid, entity_type="lokalitet",
                           entity_name=navn, field=felt, value=verdi,
                           source=kilde, observed_at=dato)

    # To lokaliteter. 10001 har alt; 10002 har verken eier eller lusetall.
    akva = []
    for eid, navn in (("10001", "TESTHOLMEN"), ("10002", "TOMHOLMEN")):
        for felt, verdi in (("navn", navn), ("kommune", "BODØ"),
                            ("fylke", "NORDLAND"), ("breddegrad", "67.1"),
                            ("lengdegrad", "14.2"), ("kapasitet", "780.0")):
            akva.append(obs(eid, felt, verdi, "akvakultur", "2026-09-14", navn))
    akva.append(obs("10001", "tillatelser", "N-T-0001", "akvakultur",
                    "2026-09-14", "TESTHOLMEN"))
    snap.write(akva, "2026-09-14")

    eierskap = [
        Observation(entity_id="N-T-0001", entity_type="tillatelse",
                    entity_name="N-T-0001", field=felt, value=verdi,
                    source="eierskap", observed_at="2026-09-14")
        for felt, verdi in (("eier_navn", "TESTLAKS AS"),
                            ("eier_orgnr", "912345678"),
                            ("organisasjonsform", "AS"),
                            ("lokaliteter", "10001"))
    ]
    snap.write(eierskap, "2026-09-14")

    # Enhetsregisteret: eieren av N-T-0001. `les_felles()` krever et
    # snapshot her fra 20.09.2026, da selskapssidene kom til — en kilde
    # som mangler skal kaste, ikke gi en tom dict i stillhet.
    snap.write([
        Observation(entity_id="912345678", entity_type="selskap",
                    entity_name="TESTLAKS AS", field=felt, value=verdi,
                    source="enhetsregisteret", observed_at="2026-09-14")
        for felt, verdi in (("navn", "TESTLAKS AS"),
                            ("organisasjonsform", "AS"),
                            ("kommune", "BODØ"),
                            ("naeringskode", "03.211"),
                            ("konkurs", "False"))
    ], "2026-09-14")

    for dato, lus in (("2026-08-10", "0.12"), ("2026-08-17", "")):
        rader = [obs("10001", "lus_er_rapportert",
                     "True" if lus else "False", "lusetall", dato, "TESTHOLMEN")]
        if lus:
            rader.append(obs("10001", "voksne_hunnlus", lus, "lusetall",
                             dato, "TESTHOLMEN"))
        snap.write(rader, dato)
    return rot


def test_batch_gir_samme_side_som_enkelt(datamappe):
    """Den ene invarianten hele batchen hviler på.

    To veier til samme side som kan svare ulikt, er formen F6 og F7
    hadde: et andre oppslag som i visse tilfeller gir noe annet enn det
    første. Her ville følgen vært at en side bygget alene og den samme
    sida bygget i batch viste ulike tall — og ingen av dem ville sagt fra."""
    felles = nettsted.les_felles()
    for loknr in ("10001", "10002"):
        assert nettsted.bygg_lokalitet(loknr) == \
            nettsted.bygg_lokalitet(loknr, felles)


def test_skriv_alle_gir_en_mappe_med_side_og_csv_per_lokalitet(datamappe, tmp_path):
    ut = tmp_path / "nettsted"
    logg, tider = nettsted.skriv_alle(ut)

    assert logg.sider == 2
    assert logg.feilet == []
    for loknr in ("10001", "10002"):
        assert (ut / "lokalitet" / loknr / "index.html").is_file()
        assert (ut / "lokalitet" / loknr / nettsted.CSV_FILNAVN).is_file()
    # Én fase per sidetype, og hver fase MÅLES. En fase som ikke måles
    # er en fase ingen ser vokse.
    assert set(tider) == {"felleslesing", "tidsakse", "malkompilering",
                          "rendring_og_skriving", "produksjonsomraader",
                          "selskaper", "forside", "indekser", "kommuner",
                          "fasiten", "endringssider", "feeder", "maskinfiler",
                          "kvalitet", "sokeindeks"}
    # De forseglede anslagene trenger ingen data: fila og stempelet for
    # hver av de to forseglingene ligger i bygget uansett.
    assert logg.forseglede == 4
    assert len(list((ut / "fasiten").rglob("*.md.ots"))) == 2
    # Siden som forklarer dem, og oversikten, står i sitemapen og llms.txt.
    for sti in ("/fasiten/", "/fasiten/havbruksfondet-2026/"):
        assert (ut / sti.strip("/") / "index.html").is_file(), sti
        assert f"{sti}</loc>" in (ut / "sitemap.xml").read_text("utf-8"), sti
    assert "/fasiten/)" in (ut / "llms.txt").read_text("utf-8")
    for fil in ("sitemap.xml", "robots.txt", "llms.txt", "om/index.html",
                "kvalitet.json", "kvalitet/index.html"):
        assert (ut / fil).is_file(), fil
    assert logg.indekssider == 3
    for sti in ("lokalitet", "produksjonsomrade", "selskap"):
        assert (ut / sti / "index.html").is_file()
    assert (ut / "index.html").is_file()
    # Fiksturen har én eier med én tillatelse.
    assert logg.selskapssider == 1
    assert (ut / "selskap" / "912345678" / "index.html").is_file()
    # Fiksturen har ingen lokalitet med produksjonsområde, så det skal
    # ikke bli noen PO-side — og det er en ekte prøve på at lista bygges
    # av dataene og ikke av tretten hardkodede numre.
    assert logg.po_sider == 0
    # INDEKSEN finnes likevel — en tom liste er et svar, og en
    # manglende indeks ville gitt 404 på en lenke forsiden alltid har.
    # Det som ikke skal finnes, er en nummerert områdeside.
    assert (ut / "produksjonsomrade" / "index.html").is_file()
    assert [m.name for m in (ut / "produksjonsomrade").iterdir()] == ["index.html"]


def test_bygget_bytter_inn_en_tom_mappe_og_etterlater_ingenting(
        tmp_path, monkeypatch, capsys):
    """En fil fra en TIDLIGERE bygging skal ikke overleve.

    MÅLT 26.09.2026 på `data/nettsted`: 119 filer ingen bygging fra
    main lager lenger. Tre var herofotografiene, som porten stoppet
    publiseringen på; 116 var pagefind-indeksfiler med
    innholdsadresserte navn, som får nytt navn ved hver bygging og
    hadde hopet seg opp usett i ukevis.

    Feilen var ikke filene. Feilen var at en målmappe som skrives oppå,
    er summen av ALLE byggingene som noen gang har truffet den.

    Prøven planter nettopp de tre filene og krever at de er borte.
    `skriv_alle` byttes ut: spørsmålet her er om `main()` bygger i en
    tom mappe og bytter den inn, ikke hva bygget legger i den, og et
    ekte bygg tar seksti sekunder.
    """
    import sys

    ut = tmp_path / "nettsted"
    (ut / "bilde").mkdir(parents=True)
    for bredde in (800, 1600, 2400):
        (ut / "bilde" / f"hero-{bredde}.jpg").write_bytes(b"gammelt bilde")
    (ut / "pagefind").mkdir()
    (ut / "pagefind" / "nb_gammel.pf_index").write_bytes(b"gammel indeks")

    def falskt_bygg(rot, grense=None):
        (rot / "index.html").write_text("ny forside", encoding="utf-8")
        (rot / "pagefind").mkdir()
        (rot / "pagefind" / "nb_ny.pf_index").write_bytes(b"ny indeks")
        return nettsted.Byggelogg(sider=1), {"alt": 0.1}

    monkeypatch.setattr(nettsted, "skriv_alle", falskt_bygg)
    monkeypatch.setattr(sys, "argv", ["nettsted.py", "--alle", "--uten-vakt",
                                      "--ut", str(ut)])
    assert nettsted.main() == 0

    igjen = sorted(str(f.relative_to(ut)) for f in ut.rglob("*") if f.is_file())
    assert igjen == ["index.html", "pagefind/nb_ny.pf_index"], igjen
    assert not (ut / nettsted.ARBEIDSMAPPE).exists(), "byggemappa ble stående"
    assert not list(tmp_path.glob(".nettsted.*")), \
        "en midlertidig mappe ble liggende ved siden av målmappa"


def test_et_feilet_bygg_lar_den_gamle_mappa_sta(tmp_path, monkeypatch):
    """Byttet skjer bare når bygget gikk.

    Et bygg som river ned siden før det vet om det klarer å sette opp
    en ny, er verre enn et bygg som etterlater gamle filer: det første
    er en side som er borte, det andre en side som er for stor.
    """
    import sys

    ut = tmp_path / "nettsted"
    ut.mkdir()
    (ut / "index.html").write_text("forrige uke", encoding="utf-8")

    def falskt_bygg(rot, grense=None):
        (rot / "index.html").write_text("halvferdig", encoding="utf-8")
        return nettsted.Byggelogg(sider=1, feilet=[("31397", "krasj")]), \
            {"alt": 0.1}

    monkeypatch.setattr(nettsted, "skriv_alle", falskt_bygg)
    monkeypatch.setattr(sys, "argv", ["nettsted.py", "--alle", "--uten-vakt",
                                      "--ut", str(ut)])
    assert nettsted.main() == 1
    assert (ut / "index.html").read_text(encoding="utf-8") == "forrige uke"
    assert (ut / nettsted.ARBEIDSMAPPE / "index.html").read_text(
        encoding="utf-8") == "halvferdig", "det halvferdige er ikke til ettersyn"


def test_byggelogget_teller_det_som_ikke_gikk_rent(datamappe, tmp_path):
    """Et bygg som bare sier «ferdig» skjuler nøyaktig det man trenger å
    vite. Kategoriene skrives også når de er null — et tall man bare ser
    når det er galt, er et tall ingen kjenner normalverdien til."""
    logg, _ = nettsted.skriv_alle(tmp_path / "nettsted")

    assert logg.uten_eier == ["10002"]
    assert logg.uten_tillatelser == ["10002"]
    assert logg.uten_lusetall == ["10002"]
    assert logg.uten_koordinater == []
    assert sorted(logg.uten_prodomraade) == ["10001", "10002"]


def test_en_feilende_side_feller_ikke_de_andre(datamappe, tmp_path, monkeypatch):
    """Samme regel som `runner.run_all()`: én knekt ting koster én ting.

    Feilen føres med lokalitetsnummer og melding, og byggingen ender
    rødt — den forsvinner ikke."""
    ekte = nettsted.bygg_lokalitet

    def sprekk(loknr, felles=None):
        if loknr == "10001":
            raise ValueError("konstruert feil")
        return ekte(loknr, felles)

    monkeypatch.setattr(nettsted, "bygg_lokalitet", sprekk)
    logg, _ = nettsted.skriv_alle(tmp_path / "nettsted")

    assert logg.sider == 1
    assert logg.feilet == [("10001", "ValueError: konstruert feil")]
    assert (tmp_path / "nettsted" / "lokalitet" / "10002" / "index.html").is_file()


def test_lokalitet_uten_lusetall_gir_ingen_tom_datetime(datamappe, tmp_path):
    """MÅLT 17.09.2026 over alle 1782 sider: 4 lokaliteter finnes ikke i
    noe lusetallsnapshot, og de fikk `<time datetime=""></time>` og
    «siste 0 uker … 0 av 0 uker, og i alle sammen står Rapportert: nei».

    `datetime=""` er ugyldig HTML, og setningen er en påstand om uker som
    ikke finnes. INGENTING KASTET: `StrictUndefined` fanger en manglende
    NØKKEL, ikke en tom VERDI. Det ble funnet ved å lese utputtet, ikke
    ved at bygget ble rødt — og det er derfor denne testen finnes."""
    ut = tmp_path / "nettsted"
    nettsted.skriv_alle(ut)
    html = (ut / "lokalitet" / "10002" / "index.html").read_text()

    assert 'datetime=""' not in html
    assert "Ingen lusetall rapportert." in html
    assert "siste 0 uker" not in html
    # Ingen tabell uten ett eneste lusetall (16c, tillegg 8), men ankeret
    # står på linja med nedlastingene, så en lenke dit ikke dør.
    assert '<table id="lusetall-uke"' not in html
    assert html.count('id="lusetall-uke"') == 1


def test_csv_uten_uker_paastaar_ikke_et_spenn(datamappe, tmp_path):
    """Første utgave skrev «Ukentlig serie  til , 0 uker» — to tomme
    spenn og en påstand om en serie som ikke finnes.

    Fila skrives likevel: «vi har sett etter og ikke funnet noe» er et
    svar, og 404 er det ikke."""
    ut = tmp_path / "nettsted"
    nettsted.skriv_alle(ut)
    csv = (ut / "lokalitet" / "10002" / nettsted.CSV_FILNAVN).read_text()

    assert "Ukentlig serie  til" not in csv
    assert "INGEN UKER" in csv
    assert "Data levert av BarentsWatch" in csv
    assert csv.strip().splitlines()[-1].startswith("lokalitetsnummer,")


# ---- den siterbare CSV-en ---------------------------------------------
#
# Tabellen viser 52 uker, serien er 764. Hele den skal kunne siteres, og
# da må den ligge på en adresse noen kan lenke til. Se
# docs/beslutninger/2026-09-16-url-struktur.md punkt 8.


def _csv(**overstyr) -> str:
    lok = {
        "loknr": "31397", "navn": "OTERNESET", "kommune": "HARSTAD",
        "lus_fra": "2012-01-02", "lus_til": "2026-08-17",
        "lus_uker": 764, "lus_uten_tall": 207, "lus_med_tall": 557,
        "lusetall_snapshots": 765,
        "lus_mangler": [], "lus_mangler_tekst": "",
        "lus_serie": [_uke_raa()],
    }
    lok.update(overstyr)
    return nettsted.csv_tekst(lok, nettsted.attribusjon(["lusetall"]),
                              "2026-09-16")


def _datarader(tekst: str) -> list[str]:
    return [l for l in tekst.splitlines() if l and not l.startswith("#")]


def test_csv_bærer_attribusjonen_i_fila():
    """Ikke i en sidecar. En sidecar er borte i det øyeblikket noen
    laster ned CSV-en alene, som er nøyaktig det man gjør med en CSV —
    og BarentsWatch krever synlighet for SLUTTBRUKER, ikke for den som
    fant begge filene."""
    tekst = _csv()
    assert "# Data levert av BarentsWatch" in tekst
    assert ("# Opplysninger om lakselus, rensefisk og medikamentbruk er "
            "hentet fra Mattilsynet.") in tekst


def test_csv_attribusjonen_hentes_fra_kilden():
    """Samme indeks som bunnteksten på siden bruker, så de to kan ikke
    bli uenige. Skrevet av her, ville CSV-en blitt stående med gammel
    ordlyd den dagen vilkåret endres."""
    for setning in nettsted.attribusjon(["lusetall"]):
        assert f"# {setning}" in _csv()


def test_csv_bærer_BARE_lusetallkildens_attribusjon():
    """Fila inneholder bare lusetall. Å legge alle fire kildenes
    setninger i hodet ville vært en påstand om at Fiskeridirektoratet har
    levert noe her."""
    tekst = _csv()
    assert "Kilde: Fiskeridirektoratet" not in tekst
    assert "Brønnøysundregistrene" not in tekst


def test_csv_sier_hvordan_den_skal_leses():
    """RFC 4180 kjenner ingen kommentarsyntaks. En leser som ikke hopper
    over `#`-linjene får den første som kolonneoverskrifter — og derfor
    står lesemåten i fila og ikke bare i et notat."""
    assert 'comment_prefix="#"' in _csv()


def test_csv_har_hele_serien_ikke_utsnittet():
    """Hele poenget. Tabellen viser slutten av serien; fila er serien."""
    uker = [_uke_raa(dato=f"2026-0{m}-01", iso_uke=f"{m:02d}")
            for m in range(1, 10)]
    rader = _datarader(_csv(lus_serie=uker, lus_uker=len(uker)))
    assert len(rader) == 1 + len(uker)          # overskrift + radene


def test_csv_har_kildens_egne_verdier_uoversatt():
    """BarentsWatch-vilkåret sier uttrykkelig at datainnholdet ikke skal
    endres. `ja`/`nei` og «–» er VÅR lesning, og de hører hjemme i
    HTML-en."""
    rad = _datarader(_csv())[1]
    assert "True" in rad and "ja" not in rad
    assert nettsted.INGEN_VERDI not in rad


def test_csv_lar_fravaer_vaere_tomt_og_ikke_null():
    """Samme skille som i HTML, uttrykt slik en parser leser det: en tom
    celle er ikke tallet 0. `lus_er_rapportert` på samme rad er det som
    gjør fraværet lesbart."""
    tomt = _uke_raa(voksne_hunnlus="", lus_er_rapportert="False")
    rad = _datarader(_csv(lus_serie=[tomt]))[1]
    felter = rad.split(",")
    kolonner = list(nettsted.CSV_KOLONNER)
    assert felter[kolonner.index("voksne_hunnlus")] == ""
    assert felter[kolonner.index("lus_er_rapportert")] == "False"


def test_csv_kan_leses_av_en_vanlig_parser():
    """Prøven som teller: går fila gjennom `csv`-modulen med
    kommentarlinjene hoppet over, og kommer tallene ut igjen?"""
    import csv as csvmodul

    tekst = _csv()
    rader = list(csvmodul.DictReader(_datarader(tekst)))
    assert len(rader) == 1
    assert rader[0]["lokalitetsnummer"] == "31397"
    assert rader[0]["voksne_hunnlus"] == "0.0045454544"
    assert rader[0]["iso_aar"] == "2026" and rader[0]["iso_uke"] == "33"


def test_csv_kolonnene_er_en_kontrakt():
    """Kolonnenavn er en kontrakt mot enhver som har lastet ned fila.
    Endres ett av dem, er det en brutt lesning for alle som har skrevet
    et skript mot den — samme klasse løfte som ankerne."""
    assert nettsted.CSV_KOLONNER == (
        "lokalitetsnummer", "dato", "iso_aar", "iso_uke",
        "voksne_hunnlus", "lus_er_rapportert", "har_laksefisk", "brakklagt",
        "har_medikamentell_behandling", "har_mekanisk_fjerning",
        "har_rensefisk")


def test_filnavnene_staar_ett_sted():
    """Navnene står på disk, i lenkene fra sida og i `contentUrl`. Tre
    strenger som skal si det samme er formen F6 og F7 hadde."""
    html = _side()
    for navn in (_XLSX, _ZIP):
        assert f'href="{navn}"' in html
    assert [d["contentUrl"] for d in _jsonld_av(html)["distribution"]] == [
        _XLSX, _ZIP]


def test_jsonld_distribution_peker_paa_hele_serien():
    xlsx, zip_ = _jsonld_av(_side())["distribution"]
    assert xlsx["@type"] == zip_["@type"] == "DataDownload"
    assert xlsx["encodingFormat"] == nettsted.XLSX_MIME
    assert zip_["encodingFormat"] == "application/zip"
    for d in (xlsx, zip_):
        # HELE attribusjonen, også dataeieren (rødt lag F14).
        assert d["creditText"] == nettsted.kredittekst(
            nettsted.kildevilkaar()["lusetall"])
        assert "Mattilsynet" in d["creditText"]
        assert "764 uker" in d["description"]


def test_jsonld_contentUrl_er_relativ():
    """Domenet finnes ikke ennå. JSON-LD løser relative IRI-er mot
    dokumentets egen adresse, så et relativt filnavn peker riktig uansett
    hvilket vertsnavn siden havner på — og et påfunnet domene ville vært
    en påstand om noe som ikke er avgjort."""
    for d in _jsonld_av(_side())["distribution"]:
        assert not d["contentUrl"].startswith(("http://", "https://", "/"))


def test_siden_lenker_til_nedlastingene():
    """Filene er ikke siterbare hvis ingen finner dem."""
    html = _side()
    assert f'<a href="{_XLSX}">' in html
    assert f'<a href="{_ZIP}">' in html
    assert "764 uker" in html


def test_den_gamle_csv_en_er_ikke_lenger_et_tilbud():
    """`lusetall.csv` svarer fortsatt på sin gamle adresse, men den er
    ikke knappen og står ikke i JSON-LD-en. Fram til 07.10.2026 var den
    begge deler."""
    html = _side()
    assert nettsted.CSV_FILNAVN not in html


def test_serien_og_tabellen_kommer_fra_samme_liste():
    """Det som gjør at CSV-en og tabellen ikke kan bli uenige.

    `bygg_lokalitet()` legger hele serien i `lus_serie` og viser slutten
    av den i `lus`. Leste de to hver sin kilde, kunne de sagt forskjellig
    om samme uke — og da ville fila og siden vært to påstander."""
    uker = [_uke_raa(dato=f"2026-0{m}-01", voksne_hunnlus=f"0.{m}")
            for m in range(1, 5)]
    vist = nettsted.til_visning(list(reversed(uker))[:2])
    html = _side(lus_serie=uker, lus=vist, lus_uker=len(uker))

    assert "0.4" in html and "0.3" in html      # de to viste ukene
    assert ">0.1</td>" not in html              # resten står i fila


# ---- hva som telles som en endring ------------------------------------

def test_maaleserier_telles_ikke_som_registerendringer():
    """Skillet er en LISTE og ikke en heuristikk, av samme grunn som
    `changelog.TAUSHETSKILDER` er det: en kilde som ikke står der
    behandles som en registerkilde, altså VISES, og usikkerhet ser ut
    som usikkerhet framfor å forsvinne."""
    assert nettsted.MAALESERIER == {"lusetall", "sjotemperatur", "biomasse"}
    assert "akvakultur" not in nettsted.MAALESERIER
    assert "eierskap" not in nettsted.MAALESERIER

    # `biomasse` kom inn 20.09.2026 med produksjonsområdesidene: månedlige
    # beholdningstall per område, MÅLT 10 990 changelog-rader mot
    # trafikklysvedtakets 47. Den endrer ingenting for lokalitetssidene —
    # biomasse har 14 entity_id-er i changeloggen (1-13 og `uten_po`), og
    # ingen av dem er et lokalitetsnummer.
    assert "trafikklysvedtak" not in nettsted.MAALESERIER


def test_siden_sier_hvor_mange_maaleserierader_som_er_holdt_utenfor():
    """Et utvalg som ikke sier at det er et utvalg, lyver ved
    utelatelse."""
    # Tusenskille fra 24.09.2026: hvert tall på siden går gjennom
    # `visningsord.tall()`.
    assert "1\u00a0284" in _side()


# ---- når kildene er uenige --------------------------------------------
#
# `akvakultur` oppgir hvilke tillatelser som ligger på lokaliteten;
# `eierskap` oppgir hvem som eier en tillatelse. MÅLT 19.09.2026: de er
# uenige om 84 tillatelsesnumre på 65 lokaliteter, 62 av dem der INGEN av
# tillatelsene finnes i eierskap.
#
# Uenigheten er vår egen: alle 84 finnes hos Fiskeridirektoratet med 200
# OK, og for TRETTØY (11517) er alle 14 AKTIVE. Det som mangler er
# EIEREN — 55 fordi kilden ikke oppgir organisasjonsnummer for
# privatpersoner, 29 fordi eieren ikke finnes i /entities. Se
# docs/REGEL-UENIGE-KILDER.md.


def test_uten_eier_er_det_akvakultur_oppgir_og_eierskap_ikke_kjenner():
    oppgitt = ["H-SO-0318", "H-SO-0341", "T-D-0009"]
    eierskap = {"T-D-0009": {"eier_navn": "SALMAR OPPDRETT AS"}}
    assert nettsted._uten_eier(oppgitt, eierskap) == ["H-SO-0318", "H-SO-0341"]


def test_raden_STÅR_med_eieren_merket_ukjent():
    """Regelen: en lokalitet der vi ikke vet hvem som eier tillatelsene
    sier DET. Den utelater ikke raden, og den viser ikke tom celle."""
    rader = nettsted._tillatelsesrader({}, ["H-SO-0318"])
    assert len(rader) == 1
    assert rader[0]["nr"] == "H-SO-0318"
    assert rader[0]["eier_navn"] == nettsted.EIER_UKJENT
    assert nettsted.EIER_UKJENT not in ("", None)


def test_ukjent_eier_merkes_med_ET_ANNET_FELT_enn_eier_navn():
    """Verdien er VÅR setning om fravær, ikke et navn fra kilden.

    Merket den som `eier_navn`, ville porten lett etter «ikke oppgitt av
    kilden» i hvitelista over navn og meldt den som `ukjent_navn` — et
    funn om vår egen forklaring."""
    import publiseringsvakt as vakt

    ukjent = nettsted._tillatelsesrader({}, ["H-SO-0318"])[0]
    assert ukjent["eier_felt"] == nettsted.EIER_UKJENT_FELT
    assert nettsted.EIER_UKJENT_FELT != "eier_navn"
    assert nettsted.EIER_UKJENT_FELT not in vakt.NAVNEFELT


def test_kjente_og_ukjente_staar_i_SAMME_tabell_sortert():
    """En egen tabell for de ukjente ville gjort fraværet til noe man kan
    overse."""
    kjent = {"T-D-0009": {"eier_navn": "SALMAR OPPDRETT AS",
                          "eier_orgnr": "928957489"}}
    rader = nettsted._tillatelsesrader(kjent, ["H-SO-0318", "Z-Z-0001"])
    assert [r["nr"] for r in rader] == ["H-SO-0318", "T-D-0009", "Z-Z-0001"]


def test_sida_SIER_at_eieren_mangler(monkeypatch):
    """Ende til ende i markupen: tallene, grunnen, og ingen tom tabell."""
    import publiseringsvakt as vakt

    # INNEHAVEREN ER UKJENT OGSÅ I TILSTANDEN: uten en tillatelse med kjent
    # eier har `_lokalitetens_selskap()` ingen å navngi. Fra 20.10.2026 er
    # navnet i tilstanden merket `eier_navn`, så fiksturens standard-
    # innehaver ville stått som et navn ved siden av to ukjente.
    html = _side(tillatelser=nettsted._tillatelsesrader(
                     {}, ["H-SO-0318", "H-SO-0329"]),
                 tillatelser_oppgitt=2, tillatelser_uten_eier=2,
                 selskap=nettsted._lokalitetens_selskap({}, [], {}))

    # Mellomrom normaliseres: captionteksten er FRI (se
    # docs/beslutninger/2026-09-19-markup-er-en-kontrakt.md), og en test
    # som låser linjeskiftene feller neste ombrekking uten grunn.
    flat = " ".join(html.split())
    assert "Eier ikke vist for 2 av 2 tillatelser" in flat
    assert "privatpersoner" in flat
    assert "H-SO-0318" in flat and "H-SO-0329" in flat

    # Merkingen: verdien står som `eier_ukjent`, ikke som et navn.
    merket = vakt.felt_verdier(html)
    assert (nettsted.EIER_UKJENT_FELT, nettsted.EIER_UKJENT) in merket
    assert not any(f == "eier_navn" for f, _v in merket)

    # OG den gamle merkingen må slippe cellen. `class="eier"` er det
    # `navn_i()` leser, og med den på plass meldte porten vår EGEN
    # forklaring som `ukjent_navn` — målt på 12 sider 19.09.2026 før
    # klassen ble gjort betinget. Klassen er fri, merkingen er ikke.
    assert nettsted.EIER_UKJENT not in vakt.navn_i(html)


def test_sida_sier_INGENTING_naar_kildene_er_enige():
    """1714 av 1779 lokaliteter er enige. De skal ikke bære en forklaring
    på et avvik som ikke finnes."""
    html = _side()
    assert "vet vi ikke hvem eieren er" not in html
    assert nettsted.EIER_UKJENT not in html


# ---- produksjonsområdesiden -------------------------------------------
#
# Trettten områder, fem fastsatte runder, og MÅLT 19 av 65 celler som
# ikke kan leses av forskriftsteksten. En slik celle SIER det.

def _po(**overstyr) -> str:
    po = {
        "nr": "4", "navn": "Nordhordland til Stadt", "status": "RØD",
        "akva_dato": "2026-09-14",
        "runder": [
            # `farge_klasse` er presentasjonskroken malen henger
            # fargeruta på, og den hentes fra `FARGE_KLASSE` framfor å
            # skrives av: en fikstur med sine egne strenger er en
            # fikstur som sier grønt om koden har byttet vokabular.
            # Den manglende fargen har INGEN klasse — det er den
            # tomme ruta, og den er stiplet, ikke fylt.
            {"aar": "2018", "farge": nettsted.FARGE_MANGLER,
             "farge_felt": nettsted.FARGE_MANGLER_FELT, "farge_klasse": "",
             "lesemaate": "", "lesemaate_tekst": nettsted.LESEMAATE["ingen"],
             "sitat": "", "sitat_dato": "", "sitat_url": "",
             "ellers": []},
            {"aar": "2020", "farge": "rød", "farge_felt": "farge",
             "farge_klasse": nettsted.FARGE_KLASSE["rod"],
             "lesemaate": "ordrett",
             "lesemaate_tekst": nettsted.LESEMAATE["ordrett"],
             "sitat": "", "sitat_dato": "", "sitat_url": "",
             "ellers": []},
            {"aar": "2022", "farge": "grønn", "farge_felt": "farge",
             "farge_klasse": nettsted.FARGE_KLASSE["gronn"],
             "lesemaate": "kapittelhjemmel",
             "lesemaate_tekst": nettsted.LESEMAATE["kapittelhjemmel"],
             "sitat": "", "sitat_dato": "", "sitat_url": "",
             "ellers": []},
            # BELEGGSGRAD TRE, fra 23.09.2026: fargeordet står i
            # departementets kunngjøring og ikke i noen forskrift.
            # Sitatet står på siden, ikke bare i koden.
            {"aar": "2024", "farge": "gul", "farge_felt": "farge",
             "farge_klasse": nettsted.FARGE_KLASSE["gul"],
             "lesemaate": "beslutning",
             "lesemaate_tekst": nettsted.LESEMAATE["beslutning"],
             "sitat": "Fem produksjonsområder får gult lys: Ryfylke (PO2)",
             "sitat_dato": "2024-03-06",
             "sitat_url": "https://www.regjeringen.no/no/aktuelt/x/id3028522/",
             "ellers": [{"lesemaate_tekst":
                             nettsted.LESEMAATE["kapittelhjemmel"],
                         "kilde": "FOR-2024-03-22-515", "farge": "gul",
                         "enig": True}]},
        ],
        # Tegnforklaring per runde: i 2018 ble røde områder IKKE
        # trukket ned, og faktaboksen i samme melding sa noe annet.
        "rundeopplysninger": [
            {"aar": "2018", "type": "Pressemelding", "dato": "2017-10-30",
             "url": "https://www.regjeringen.no/x/id2577032/",
             "tegn": [{"farge": "rod", "farge_vist": "rød",
                       "klasse": nettsted.FARGE_KLASSE["rod"],
                       "tekst": "ingen reduksjon i denne runden",
                       "sitat": "…ikke skal reduseres i denne runden.",
                       "hvor": "beslutningsavsnittet",
                       "avvik": "6 prosent ned",
                       "avvik_sitat": "…justeres med 6 prosent…",
                       "avvik_hvor": "faktaboksen"}]},
            {"aar": "2024", "type": "Nyhet", "dato": "2024-03-06",
             "url": "https://www.regjeringen.no/x/id3028522/", "tegn": []},
        ],
        # Fiksturen viser kunngjøringene, slik siden gjør den dagen
        # lisensen er belagt (`nettsted.KUNNGJORINGER_VISES`). At de IKKE
        # vises i dag, prøves av `test_kunngjoringene_vises_ikke_*`.
        "vis_kunngjoringer": True, "har_ikke_vist": False,
        # Departementets egen merknad om at området ble vurdert
        # særskilt. Ordrett, med dato og lenke — ingen tolkning.
        "saerskilt": [
            {"aar": "2024", "dato": "2024-03-06",
             "sitat": "Fargeleggingen følger direkte av handlingsregelen",
             "url": "https://www.regjeringen.no/no/aktuelt/x/id3028522/"},
        ],
        "lokaliteter": [{"loknr": "31397", "navn": "Oterneset",
                         "original": "OTERNESET",
                         "kommune": "HARSTAD", "kapasitet": "8000.0",
                         "kapasitet_enhet": "TN", "arter": "SALMON",
                         "status": "godkjent", "sist_endret": "2026-09-14",
                         "sok": "31397 oterneset harstad",
                         "selskap": {"navn": "SALMAR OPPDRETT AS",
                                     "orgnr": "928957489",
                                     "url": "/selskap/928957489/",
                                     "siden": "", "antall": 1, "flere": 0,
                                     "personform": False}}],
        "lokaliteter_antall": 1,
        "selskaper_antall": 1,
        "uten_kjent_eier": 0,
        "marg": {"kapasitet": "8 000 tonn", "kapasitet_lokaliteter": 1,
                 "andre_enheter": 0,
                 "lus": {"over": 3, "rapportert": 40, "fra": "2025-09-15",
                         "til": "2026-09-07", "uker": 52},
                 "kart": nettsted.kart.minikart()},
        "akva_hentet": "2026-09-14T04:00:00+00:00",
        "naa": {"farge": "gul", "klasse": nettsted.FARGE_KLASSE["gul"],
                "uenig": ""},
        "endringer": [{"dato": "2026-12-31", "gjelder": "lokaliteten",
                       "kilde": "trafikklysvedtak", "felt": "farge",
                       "fra": "rod", "til": "gul"}],
        "i_omraadet": [],
        # KARTET OVER OMRÅDET. Bygges av `kart.omraadekart()`; stubben
        # her er den minste formen malen kan rendre.
        "kart": {"nr": "4", "bredde": 760, "hoyde": 780.0, "serie": "n500",
                 "land": ["M0 0L760 0L760 780L0 780Z"],
                 "hav": ["M0 0L10 0L10 10Z"], "oyer": ["M2 2L4 2L4 4Z"],
                 "kyst": ["M0 0L10 10"],
                 "grense": ["M2 2L8 2L8 8Z"],
                 "lokaliteter": [{"loknr": "31397", "navn": "Oterneset",
                                  "x": 300.0, "y": 400.0}],
                 "malestokk": {"km": 50, "lengde": 120.0, "etikett": "50 km"},
                 "gitter": {"bredde": [{"d": "M0 100L760 98", "grad": 62,
                                        "etikett": "62°N", "etikett_x": 754,
                                        "etikett_y": 95.0}],
                            "lengde": [{"d": "M200 0L205 780", "x": 200.0,
                                        "grad": 6, "etikett": "6°Ø",
                                        "etikett_x": 206.0,
                                        "etikett_anker": "start"}],
                            "etikett_y_bunn": 772.0, "etiketter": False},
                 "svgbyte": 1234},
        "endringsuker": 12,
        # BIOMASSEN, flyttet hit fra lokalitetssiden (avvik 1).
        "biomasse": None,
        "biomasse_rader": [],
        "biomasse_maaneder": 0,
        "biomasse_utgitt": "",
        "maaleserie_rader": 941,
        "ubelagte_rader": 56,
        "ubelagte_kilder": ["ekspertgruppen"],
        "siter": {"url": "https://kystloggen.no/produksjonsomrade/4/",
                  "uke": "uke 38, 2026", "dato": "14. september 2026",
                  "aar": "2026", "sjekksum": "efe1c0884c4e39d20b7d775a363d"},
        # `nettsted.bevis()` med sidens kilder; tom her, se tests/test_bevis.py.
        "bevis": [],
    }
    po.update(overstyr)
    po["endringer"] = _endringsrader(po["endringer"])
    # `runder` bærer forskriftsopplysningene fra 22.09.2026. De leses av
    # kilden (`sources/trafikklysvedtak.FORSKRIFTER`), ikke skrevet av
    # her: en fikstur med sine egne URL-er er en fikstur som sier grønt
    # om lenka i koden peker et annet sted.
    po["runder"] = [dict(r, forskrift=nettsted.forskrift_for_runde(r["aar"]))
                    for r in po["runder"]]
    for l_ in po["lokaliteter"]:
        if "kapasitet_enhet" in l_:
            l_["kapasitet"] = visningsord.maalt(l_.pop("kapasitet"),
                                                l_.pop("kapasitet_enhet"))
        l_["arter"] = visningsord.verdi("arter", l_.get("arter", ""))
    return nettsted._miljo().get_template("produksjonsomrade.html.j2").render(
        po=po,
        **_grunn("produksjonsomrade/4", main_klasse="fullbredde",
                 jsonld=nettsted.jsonld_po(po, nettsted.kildevilkaar()),
                 attribusjon=nettsted.attribusjon(nettsted.PO_KILDER)))


def test_po_siden_har_tallene_og_kartet_i_hoyrespalta():
    """Stil.css avsnitt 11b, `--tre`: toppen, høyrespalta, biomassen —
    telefonens rekkefølge. Lokaliteter og selskaper står i høyrespalta og
    ikke lenger i undertittelen; to steder for to tall er ett for mye.
    Området selv er fylt med fargen nå, og er merket som gjeldende."""
    html = _po()
    flat = " ".join(html.split())
    assert 'class="ark med-marg med-marg--tre"' in html
    assert ('class="fargen-naa"' in html and
            html.index('class="fargen-naa"') < html.index('class="marg"')
            < html.index('id="biomasse-maaned"'))
    assert "Produksjonsområde 4 · 1 lokalitet" not in flat
    tekst = " ".join(re.sub(r"<[^>]+>", " ", html).split())
    assert "3 av 40 rapporterte lokalitetsuker, uke 38, 2025 til uke 37, 2026" in tekst
    kartet = html[html.index('class="mini-omraader"'):html.index('class="mini-land"')]
    gjeldende = kartet[kartet.index('href="/produksjonsomrade/4/"'):]
    assert 'aria-current="page"' in gjeldende[:60]
    assert f'class="{nettsted.FARGE_KLASSE["gul"]}"' in gjeldende.split("</a>")[0]


def test_po_marg_teller_rapporterte_lokalitetsuker_og_bare_tonn():
    """En uke uten rapport eller uten grense er verken over eller under.
    Kapasitet i andre enheter legges ikke sammen med tonn."""
    from types import SimpleNamespace
    felles = SimpleNamespace(
        akva={"1": {"kapasitet": "780", "kapasitet_enhet": "TN"},
              "2": {"kapasitet": "12", "kapasitet_enhet": "DA"}},
        lusetall_snapshots=["2026-08-31", "2026-09-07"],
        lusserier={"1": [
            {"dato": "2026-08-24", "voksne_hunnlus": "0.9", "lusegrense": "0.5"},
            {"dato": "2026-08-31", "voksne_hunnlus": "0.495", "lusegrense": "0.5"},
            {"dato": "2026-09-07", "voksne_hunnlus": "", "lusegrense": "0.5"}],
            "2": [{"dato": "2026-09-07", "voksne_hunnlus": "0.1",
                   "lusegrense": "0.5"}]})
    m = nettsted._po_marg(felles, ["1", "2"])
    assert (m["lus"]["over"], m["lus"]["rapportert"]) == (1, 2), \
        "0,495 er over etter halv-opp; uka utenfor perioden og den uten tall teller ikke"
    assert (m["kapasitet_lokaliteter"], m["andre_enheter"]) == (1, 1)
    assert m["kapasitet"] == "780\xa0tonn"


def test_celle_uten_farge_SIER_det():
    """19 av 65 celler kan ikke leses av forskriftsteksten. En tom celle
    ville latt leseren gjette at området ikke var med i ordningen."""
    html = _po()
    assert nettsted.FARGE_MANGLER in html
    # KORT celle, samme form som «rød»/«gul»/«grønn». Setningen som
    # forklarer hva fraværet betyr står i noten under tabellen — den
    # gjelder alle radene, og hadde den stått i hver celle ville én
    # celle satt bredden på hele kolonnen. MÅLT: den gjorde det.
    assert nettsted.FARGE_MANGLER == "ikke oppgitt"
    assert len(nettsted.FARGE_MANGLER) < 20, "cellen setter kolonnebredden"


def test_vedtakstabellen_gir_fargeordet_fyll_og_feltnavnet_ingen_rute():
    """Fra og Til er farger og får fyll; Felt-cella sier HVILKET felt
    («Farge») og får ingen rute. Til 08.10.2026 sto tre tomme ruter på
    hver rad, og på 390 så de ut som avkrysningsbokser."""
    html = _po()
    tabell = html[html.index('id="trafikklysvedtak-endringer"'):]
    tabell = tabell[:tabell.index("</table>")]
    assert '<td class="lys-rod" data-felt="farge">rød</td>' in tabell
    assert '<td class="lys-gul" data-felt="farge">gul</td>' in tabell
    assert '<td data-felt="farge">Farge</td>' in tabell
    css = (Path(__file__).resolve().parents[1] / "maler" / "stil.css"
           ).read_text(encoding="utf-8")
    assert ('td:where([data-felt="farge"], [data-felt="prodomraade_status"])'
            ':where(.lys-rod, .lys-gul, .lys-gronn)::before') in css


def test_fargeklasse_leser_ordet_i_begge_skrivemaater():
    assert nettsted.fargeklasse("rød") == nettsted.fargeklasse("rod") == "lys-rod"
    assert nettsted.fargeklasse("Grønn") == "lys-gronn"
    assert nettsted.fargeklasse("ikke oppgitt") == ""
    assert nettsted.fargeklasse(None) == ""


def test_manglende_farge_merkes_med_ET_ANNET_FELT_enn_farge():
    """Samme konstruksjon som `eier_ukjent`: verdien er VÅR setning om
    fravær, ikke en farge fra forskriften. Blandes de to i markupen, kan
    ingen maskin skille «rød» fra «ikke oppgitt»."""
    import publiseringsvakt as vakt

    # PAR og ikke dict: `farge` står både i fargetabellen og som feltnavn
    # i endringstabellen, og en dict ville latt den ene skjule den andre.
    # Samme egenskap som `kapasitet` har på lokalitetssiden — se
    # docs/beslutninger/2026-09-19-markup-er-en-kontrakt.md.
    merket = vakt.felt_verdier(_po())
    assert nettsted.FARGE_MANGLER_FELT != "farge"
    assert (nettsted.FARGE_MANGLER_FELT, nettsted.FARGE_MANGLER) in merket
    assert ("farge", "rød") in merket and ("farge", "grønn") in merket


def test_lesemaaten_staar_paa_siden_og_forklares():
    """To grader av belegg. `ordrett` og `kapittelhjemmel` er ikke like
    sterke, og en side som viste dem likt ville påstått et belegg den
    ikke har."""
    html = _po()
    assert "ordrett" in html and "kapittelhjemmel" in html
    assert nettsted.LESEMAATE["kapittelhjemmel"] in html


def test_maaleserier_og_ubelagte_telles_paa_po_siden():
    """Den ubelagte utelatelsen er SAGT: ekspertgruppen er UBELAGT, og
    antallet står slik at utelatelsen ikke er stille. Måletallene for
    biomasse (941 rader) står ikke lenger på siden — tekstrunden
    21.10.2026 slettet noten."""
    html = " ".join(_po().split())
    # TALLET og KILDEN, ikke setningen rundt dem. Prøven het på en
    # ordrett formulering fram til 20.09.2026 og falt da noten ble
    # skrevet om — den målte prosaen, ikke at utelatelsen var sagt.
    assert "941" not in html
    assert "56" in html, "utelatelsen er stille"
    assert "lisensen er avklart" in html, "utelatelsen er stille"
    # KILDENS EGET NAVN, ikke mappa i data/raw — se `visningsord.kilde()`.
    assert "Ekspertgruppen for vurdering av lusepåvirkning" in html, \
        "kilden er ikke navngitt"


def test_po_siden_lenker_til_hver_lokalitet():
    assert '<a href="/lokalitet/31397/">31397</a>' in _po()


def _tegnforklaringen(html: str) -> set[str]:
    """Navnene i «Hva fyllet betyr» på en områdeside."""
    blokk = html[html.index('aria-label="Hva fyllet betyr"'):]
    blokk = blokk[:blokk.index("</ul>")]
    return {" ".join(re.sub(r"<[^>]+>", "", li).split())
            for li in re.findall(r"<li>(.*?)</li>", blokk, re.S)}


def _forklart_paa_om(html: str) -> set[str]:
    """Grunnlagsnavnene /om/#trafikklys forklarer, med liten forbokstav.

    Seksjonen er en <details> med id-en fra R1c (07.12.2026); til da sto
    id-en på overskriften. Den har ingen <details> i seg."""
    seksjon = html[html.index('id="trafikklys"'):]
    seksjon = seksjon[:seksjon.index("</details>")]
    return {" ".join(n.split()).lower()
            for n in re.findall(r"<strong>([^<]+):</strong>", seksjon)}


def test_hvert_grunnlag_er_forklart_paa_om():
    """Ett grunnlag, ett navn, og hvert navn forklart. «Mer» ved
    tegnforklaringen lander på /om/#trafikklys.

    IKKE BARE TEGNFORKLARINGEN. Til 22.10.2026 prøvde denne bare de fire
    der, og «i kapitteloverskriften» sto i endringstabellen på to
    områdesider uten forklaring. Navnene generatoren kan skrive i en
    grunnlagscelle er tegnforklaringens OG `visningsord.LESEMAATE`;
    prøven mot et faktisk bygg er
    `test_hvert_grunnlag_i_bygget_er_forklart_paa_om`."""
    po = _po()
    tegn = _tegnforklaringen(po)
    assert len(tegn) == 4
    assert '<a href="/om/#trafikklys">Mer</a>' in po

    kan_vises = tegn | set(visningsord.LESEMAATE.values())
    forklart = _forklart_paa_om(_om())
    assert kan_vises - forklart == set(), "uforklart på /om/#trafikklys"
    assert forklart - kan_vises == set(), "forklart, men vises ikke"

    # CELLEN UTEN KILDE, lest av generatoren og ikke av ordlista: den
    # het «ingen bestemmelse å lese» til 22.10.2026 uten å stå i lista,
    # og ingen celle i bygget var i den, så ingen prøve så navnet.
    from types import SimpleNamespace
    tom = nettsted._fargerad("4", "1999", SimpleNamespace(po_farger={}))
    assert tom["farge"] == nettsted.FARGE_MANGLER
    assert tom["lesemaate_tekst"] in forklart


# ---- grunnlagene i det bygde nettstedet --------------------------------
#
# Krever et ferdig bygg, som `tests/test_kart.py`. Uten `HAVBRUK_NETTSTED`
# hoppes den over og sier hvorfor.

import os                                                  # noqa: E402

NETTSTED = os.environ.get("HAVBRUK_NETTSTED", "")

# Grunnlagscellene, slik malene skriver dem. «Felt»-cella i
# endringstabellen bærer også `data-felt="farge__lesemaate"`, men verdien
# der er FELTNAVNET («Grunnlag»), ikke et grunnlag.
GRUNNLAGSCELLE = re.compile(
    r'data-felt="farge__lesemaate"(?![^>]*data-label="Felt")[^>]*>([^<]+)<'
    r'|class="runde-belegg">([^<]+)<')


@pytest.mark.skipif(
    not NETTSTED,
    reason="HAVBRUK_NETTSTED peker ikke på et bygget nettsted — "
           "bygg med `python nettsted.py --alle --ut <mappe>` først")
def test_hvert_grunnlag_i_bygget_er_forklart_paa_om():
    """Hvert grunnlagsnavn som FOREKOMMER i bygget — i tegnforklaringen,
    i rundelista og i hver endringscelle — er forklart på
    /om/#trafikklys i samme bygg."""
    rot = Path(NETTSTED)
    forklart = _forklart_paa_om((rot / "om" / "index.html").read_text())
    funnet: dict[str, str] = {}
    for side in sorted(rot.rglob("*.html")):
        html = side.read_text()
        navn = {" ".join((a or b).split()) for a, b in
                GRUNNLAGSCELLE.findall(html)}
        if 'aria-label="Hva fyllet betyr"' in html:
            navn |= _tegnforklaringen(html)
        for n in navn:
            funnet.setdefault(n.lower(), str(side.relative_to(rot)))
    assert "i kapitteloverskriften" in funnet, "fant ikke de eldre cellene"
    uforklart = {n: s for n, s in funnet.items() if n not in forklart}
    assert uforklart == {}, "uforklart på /om/#trafikklys"


def test_po_siden_sier_at_inndelingen_er_dagens():
    """Området er en regulatorisk inndeling som kan tas om igjen. Siden
    bærer datoen, og at et område med nye grenser er et annet område,
    står på /om/#dekning fra 21.10.2026."""
    flat = " ".join(_po().split())
    assert "2026-09-14" in flat
    assert "Et område med nye grenser er et nytt område." in \
        " ".join(_om().split())


def test_po_siden_bruker_ikke_UBELAGT_kilde_i_bunnteksten():
    """`ekspertgruppen` er UBELAGT. Sto den i PO_KILDER, ville
    `attribusjon()` kastet — og gjorde den ikke det, ville siden påstått
    et vilkår ingen har gått god for."""
    assert "ekspertgruppen" not in nettsted.PO_KILDER
    assert set(nettsted.PO_KILDER).isdisjoint(
        nettsted.ubelagte(nettsted.kildevilkaar()))


def test_ubelagte_utledes_av_kilden_ikke_listet():
    """En liste her ville vært et andre sted sannheten kan bli gammel."""
    assert nettsted.ubelagte(nettsted.kildevilkaar()) == {"ekspertgruppen"}
    assert nettsted.ubelagte({"a": None, "b": ("x",)}) == {"a"}


# ---- selskapssiden ----------------------------------------------------
#
# Én side per organisasjonsnummer som eier minst én tillatelse. MÅLT
# 20.09.2026: 482 eiere, 360 med registerdata og 122 uten.

def _selskap(**overstyr) -> str:
    sel = {
        "orgnr": "912345678", "navn": "TESTLAKS AS",
        "har_registerdata": True,
        "register": [("navn", "TESTLAKS AS"), ("organisasjonsform", "AS")],
        "uten_registerdata_tekst": nettsted.UTEN_REGISTERDATA,
        "enhet_dato": "2026-09-14", "eierskap_dato": "2026-09-14",
        "akva_dato": "2026-09-14",
        "tillatelser": nettsted._tillatelsesrader(
            {"N-T-0001": {"eier_navn": "TESTLAKS AS",
                          "eier_orgnr": "912345678",
                          "tillatelse_type": "KOMM-MATF",
                          "kapasitet": "780.0", "kapasitet_enhet": "TN",
                          "tildelt_tid": "2004-09-29T00:00:00Z",
                          "tildelt_navn": "TESTLAKS AS"}}, []),
        "tillatelseskoder": [{"kode": "KOMM-MATF",
                              "ord": "kommersiell, matfisk"}],
        "tillatelser_antall": 1,
        "lokaliteter": [{"loknr": "10001", "navn": "Testholmen",
                         "original": "TESTHOLMEN",
                         "kommune": "BODØ", "po_kode": "8",
                         "po_navn": "Helgeland til Bodø",
                         "status": "gul",
                         "status_klasse": nettsted.FARGE_KLASSE["gul"],
                         "kapasitet": "780 tonn", "siden": "2018-03-13",
                         "egne_tillatelser": 1, "alle_tillatelser": 1,
                         "delt_slag": "egne",
                         "tillatelser": ["N-T-0001"]}],
        "lokaliteter_antall": 1,
        "lokaliteter_deling": {"egne": 1, "delt": 0, "uavklart": 0},
        "marg": {"kart": nettsted.kart.minikart([("67.2", "14.4")]),
                 "per_po": nettsted.fordeling(
                     [("8 Helgeland til Bodø", "/produksjonsomrade/8/", 1, "1")]),
                 "utenfor_po": 0},
        "overforinger": [{"dato": "2018-03-13", "tillatelse": "N-T-0001",
                          "rekkefolge": "1"}],
        "enhetsregisteret_url":
            "https://virksomhet.brreg.no/nb/oppslag/enheter/912345678",
        "samlet_kapasitet": "780 tonn", "kapasitetsenheter": 1,
        "kapasitet_per_enhet": ["780 tonn"],
        "i_arkivet_siden": "2018-03-13",
        "endringer": [], "aapen_liste": nettsted.SELSKAP_AAPEN_LISTE,
        "nyeste_endringer": nettsted.SELSKAP_NYESTE_ENDRINGER,
        "endringsvindu": {"fra": "2026-09-02", "til": "2026-09-14",
                          "hele": False, "uker": 13},
        # «Gikk ut» er UTLEDET — registeret journalfører bare ankomster.
        # Se `bygg_selskap()`.
        "eierskapslinje": [
            {"dato": "2018-03-13", "tillatelse": "N-T-0001", "navn": "",
             "navn_felt": "", "retning": "inn", "slag": "Kom til",
             "hva": "N-T-0001 overført hit",
             "presisjon": "journalført senest denne datoen"}],
        "kom_til": 1, "gikk_ut": 0,
        "siter": {"url": "https://kystloggen.no/selskap/912345678/",
                  "uke": "uke 38, 2026", "dato": "14. september 2026",
                  "aar": "2026", "sjekksum": "efe1c0884c4e39d20b7d775a363d"},
        # `Felles.bevis_selskap`; tom her, se tests/test_bevis.py.
        "bevis": [],
    }
    sel.update(overstyr)
    jsonld_raa = dict(sel)          # JSON-LD leser KILDENS verdier
    sel["register"] = _visning(sel["register"], "enhetsregisteret")
    for t_ in sel["tillatelser"]:
        if "kapasitet_enhet" in t_:
            t_["kapasitet"] = visningsord.maalt(t_.pop("kapasitet"),
                                                t_.pop("kapasitet_enhet"))
        t_.setdefault("siden", "2018-03-13")
    return nettsted._miljo().get_template("selskap.html.j2").render(
        sel=sel,
        **_grunn("selskap/928957489", main_klasse="fullbredde",
                 jsonld=nettsted.jsonld_selskap(jsonld_raa,
                                                nettsted.kildevilkaar()),
                 attribusjon=nettsted.attribusjon(nettsted.SELSKAPSKILDER)))


def test_selskap_uten_registerdata_SIER_det():
    """En tom registertabell ville latt leseren tro at selskapet ikke
    finnes, når det er UTVALGET vårt som ikke når det.

    TALLET STÅR IKKE LENGER HER. «121 av 481 eiere er i denne
    situasjonen (målt 22.09.2026)» var skrevet inn i malen og gjaldt én
    dag; det samme tallet står på /selskap/, regnet ved bygging.
    """
    html = " ".join(_selskap(har_registerdata=False, register=[]).split())
    assert "Vi har ingen registerdata for dette selskapet" in html
    assert nettsted.UTEN_REGISTERDATA in html
    assert "121 av 481" not in html


def test_manglende_registerdata_merkes_som_eget_felt():
    import publiseringsvakt as vakt

    merket = vakt.felt_verdier(_selskap(har_registerdata=False, register=[]))
    assert ("registerdata_mangler", nettsted.UTEN_REGISTERDATA) in merket


def test_selskap_med_registerdata_sier_ingenting_om_fravaer():
    html = " ".join(_selskap().split())
    assert "Vi har ingen registerdata" not in html


def test_selskapssiden_bruker_SAMME_radbygger_som_lokalitetssiden():
    """`_tillatelsesrader()` er den ene veien en tillatelsesrad blir til.
    To veier som skal si det samme om hvem som eier hva, er formen F6 og
    F7 hadde — og her bærer raden nettopp det."""
    rader = nettsted._tillatelsesrader(
        {"N-T-0001": {"eier_navn": "TESTLAKS AS"}}, [])
    assert rader[0]["eier_felt"] == "eier_navn"
    assert "N-T-0001" in _selskap()


def test_en_tillatelse_uten_eier_kan_ikke_havne_paa_en_selskapsside():
    """Invarianten uenighetsregelen hviler på: en lokalitet der eieren
    ikke er oppgitt skal ikke dukke opp under et selskap som ikke eier
    den.

    Den følger av konstruksjonen — sidens tillatelser er de som har
    DETTE orgnummeret i `eier_orgnr`, og en tillatelse uten eier har
    ingen — men en invariant uten test er en hensikt."""
    from types import SimpleNamespace

    felles = SimpleNamespace(
        bevis_selskap=[],
        tillatelser_per_eier={"912345678": ["N-T-0001"]},
        eierskap={"N-T-0001": {"eier_navn": "TESTLAKS AS",
                               "eier_orgnr": "912345678",
                               "lokaliteter": "10001"},
                  # Uten eier: står i eierskap-indeksen for INGEN.
                  "H-SO-0318": {"lokaliteter": "11517"}},
        enhet={}, enhet_dato="2026-09-14", eierskap_dato="2026-09-14",
        akva_dato="2026-09-14",
        akva={"10001": {"navn": "TESTHOLMEN"}, "11517": {"navn": "TRETTØY"}},
        former={}, overforinger_per_tillatelse={},
        dekning_fra=[], registerendringer={})

    sel = nettsted.bygg_selskap("912345678", felles)
    numre = [t["nr"] for t in sel["tillatelser"]]
    assert numre == ["N-T-0001"]
    assert "H-SO-0318" not in numre
    assert [l["loknr"] for l in sel["lokaliteter"]] == ["10001"]
    assert "11517" not in [l["loknr"] for l in sel["lokaliteter"]]


def test_gikk_ut_overskriver_ikke_selskapets_navn():
    """Regresjon fra d934c10: «Gikk ut»-løkka gjenbrukte variabelen
    `navn`, og selskapet fikk MOTTAKERENS navn i tittelen. MÅLT
    05.10.2026: 28 selskapssider mot ekte data."""
    from types import SimpleNamespace

    felles = SimpleNamespace(
        bevis_selskap=[],
        tillatelser_per_eier={"912345678": ["N-T-0001"]},
        eierskap={"N-T-0001": {"eier_navn": "TESTLAKS AS",
                               "eier_orgnr": "912345678",
                               "lokaliteter": "10001"}},
        enhet={}, enhet_dato="2026-09-14", eierskap_dato="2026-09-14",
        akva_dato="2026-09-14", akva={"10001": {"navn": "TESTHOLMEN"}},
        dekning_fra=[], registerendringer={},
        former={}, overforinger_per_tillatelse={"N-T-0002": [
            {"journal_dato": "2018-01-01", "rekkefolge": "1",
             "mottaker_orgnr": "912345678", "mottaker_navn": "TESTLAKS AS"},
            {"journal_dato": "2020-01-01", "rekkefolge": "2",
             "mottaker_orgnr": "987654321",
             "mottaker_navn": "ANDRE TESTVIK AS"}]})

    sel = nettsted.bygg_selskap("912345678", felles)
    assert sel["navn"] == "TESTLAKS AS"
    ut = [o for o in sel["eierskapslinje"] if o["retning"] == "ut"]
    assert [o["navn"] for o in ut] == ["ANDRE TESTVIK AS"]


def test_selskapssiden_lenker_til_lokalitet_og_produksjonsomrade():
    html = _selskap()
    assert '<a href="/lokalitet/10001/">10001</a>' in html
    assert '/produksjonsomrade/8/' in html


def test_selskapssiden_sier_at_den_ikke_viser_konsern():
    """Rolledata er persondata og hentes ikke. At det er et VALG og ikke
    en mangel, skal stå på siden."""
    flat = " ".join(_selskap().split())
    assert "Siden viser ikke konsern" in flat
    assert "Hva vi ikke henter" in flat


def test_en_eier_kilden_kaller_person_faar_ingen_side():
    """MÅLT 20.09.2026: porten fant tre funn på `/selskap/954744469/` —
    partrederiet som eier H-FJ-0018. Lesedøra er blind for det, fordi
    snapshotet bare bærer pub-aquas eget ord (`eier_type`) og ingen
    oversatt `organisasjonsform`. Se sektornotatets punkt 7.2.

    På en lokalitetsside er følgen én rad. På en selskapsside er følgen
    en hel side om navngitte mennesker, og et URL-rom er en liste over
    hvem som finnes selv om siden er tom."""
    from types import SimpleNamespace

    felles = SimpleNamespace(
        bevis_selskap=[],
        tillatelser_per_eier={"954744469": ["H-FJ-0018"],
                              "912345678": ["N-T-0001"]},
        eierskap={"H-FJ-0018": {"eier_type": "JointlyOwnedShippingCompany"},
                  "N-T-0001": {"eier_type": "LimitedLiabilityCompany"}})

    assert nettsted.personeier("954744469", felles) is True
    assert nettsted.personeier("912345678", felles) is False


def test_personeier_spor_KILDEN_og_ikke_en_egen_liste():
    """Oversettelsen mellom pub-aquas ord og Brregs koder bor i
    `sources/eierskap.FORM_KART`. En kopi her ville vært to lister som
    skal si det samme — formen F6 og F7 hadde."""
    import inspect

    from sources.eierskap import er_person

    assert er_person("JointlyOwnedShippingCompany") is True
    kilde = inspect.getsource(nettsted.personeier)
    assert "from sources.eierskap import er_person" in kilde
    assert "FORM_KART" not in kilde.split('"""')[-1]


# ---- forsiden og kartet -----------------------------------------------
#
# Statisk SVG, generert ved bygging. MÅLT 20.09.2026: 1782 punkter,
# 82 kB, 0 lokaliteter uten koordinater.

def _akva(**lok):
    return {k: v for k, v in lok.items()}


def test_kartet_projiserer_med_breddekorreksjon():
    """Uten `cos(lat)` blir Finnmark dobbelt så bredt som det er.
    Korreksjonen tas på MIDTBREDDEN: én per punkt ville krummet kysten,
    altså vært en annen projeksjon enn den siden sier den bruker."""
    akva = {
        "1": {"breddegrad": "58.0", "lengdegrad": "5.0"},
        "2": {"breddegrad": "71.0", "lengdegrad": "5.0"},
        "3": {"breddegrad": "58.0", "lengdegrad": "31.0"},
    }
    punkter, uten, hoyde, _g = nettsted.kartpunkter(akva)
    assert uten == []
    px = {p["loknr"]: p for p in punkter}
    # Samme lengdegrad -> samme x, uansett breddegrad.
    assert px["1"]["x"] == px["2"]["x"]
    # Nordligst -> minst y (y vokser nedover i SVG).
    assert px["2"]["y"] < px["1"]["y"]
    # Bredden er klemt sammen: 26 lengdegrader gir mindre enn 26 * skala.
    assert px["3"]["x"] - px["1"]["x"] < nettsted.KART_BREDDE
    assert hoyde > 0


def test_lokalitet_uten_koordinater_utelates_men_forsvinner_ikke():
    """Et punkt som mangler skal ikke bare forsvinne.
    Uenighetsregelen i et annet format."""
    akva = {
        "10001": {"breddegrad": "60.0", "lengdegrad": "5.0"},
        "10002": {"breddegrad": "", "lengdegrad": "5.0"},
        "10003": {"lengdegrad": "5.0"},
    }
    punkter, uten, _h, _g = nettsted.kartpunkter(akva)
    assert [p["loknr"] for p in punkter] == ["10001"]
    assert uten == ["10002", "10003"]


def _forside(grunn: dict | None = None, **overstyr) -> str:
    """Forsiden rendret av en fikstur.

    NØKLENE MÅ FØLGE `bygg_forside`: malen kjører med `StrictUndefined`,
    så en nøkkel som mangler her feller prøvene framfor å rendre et
    hull. Det er meningen — da er det denne fila som må rettes når
    forsiden får en ny verdi, og ikke utputtet som blir stille feil.

    `grunn` overstyrer nøklene grunnmalen får (`_grunn()`), til prøven
    som trenger en kontaktadresse.
    """
    omraade = {
        "nr": "4", "navn": "Nordhordland til Stadt", "lokaliteter": 137,
        "farge": "gul", "farge_klasse": "lys-gul", "uenig": "",
        "stripe": [{"aar": "2024", "farge": "rød", "klasse": "lys-rod",
                    "tittel": "2024: rød"},
                   {"aar": "2026", "farge": "gul", "klasse": "lys-gul",
                    "tittel": "2026: gul"}],
        "historie": "rød → gul",
    }
    hendelse = {
        "dato": "2026-09-21", "uke": "2026-39", "type": "trafikklys",
        "type_navn": "Trafikklys", "kilde": "akvakultur",
        "entity_id": "31397", "felt": "prodomraade_status",
        "etikett": "Trafikklysfarge", "fra": "rød", "til": "gul",
        "fra_klasse": "lys-rod", "til_klasse": "lys-gul", "er_farge": True,
        "gjelder": "Oterneset", "gjelder_url": "/lokalitet/31397/",
        "gjelder_felt": "entity_name", "identitet": "31397",
        "gjelder_slag": "lokalitet", "lokalitet": "Oterneset",
        "lokalitet_url": "/lokalitet/31397/", "kommune": "HARSTAD",
        "po": "4", "po_navn": "Nordhordland til Stadt",
        "fra_felt": "prodomraade_status", "til_felt": "prodomraade_status",
        # TOM FORSKJELL = pil-formen. `prodomraade_status` er ikke et
        # listefelt, og stubben speiler det `_hendelse()` faktisk
        # skriver — se `nettsted._differanse()`.
        "differanse": [],
        "anonym": False,
    }
    uke = {
        "slug": "2026-39", "aar": "2026", "ukenr": "39",
        "vist": "uke 39, 2026", "spenn": "21.–27. september 2026",
        "datoer": ["2026-09-21"], "forste_dato": "2026-09-21",
        "siste_dato": "2026-09-21", "hendelser": [hendelse],
        "ledet": [hendelse], "egen_del": [],
        # TRE TALL SOM IKKE ER DET SAMME: 38 i overskriften, 402
        # selskapsdata for seg, 13 felt som kom eller gikk.
        "antall": 38, "antall_rader": 453, "antall_i_fila": 455,
        "antall_egen_del": 402,
        "antall_med_egen_del": 440,
        "merke": ("Observert 21. september 2026, endringer siden "
                  "14.–15. september"),
        "observert_datoer": ["2026-09-21"],
        "forrige_datoer": ["2026-09-14", "2026-09-15"],
        "utenfor_tellingen": 13,
        # ORDENE FOR SORTERINGEN, som `les_endringsuker()` skriver dem.
        "sortert_etter": "dato, så type, så navn",
        "ledet_slag": "trafikklys og tillatelser",
        "typer": [dict(k, antall=(4 if k["id"] == "trafikklys" else 0))
                  for k in nettsted.ENDRINGSTYPER],
        "utenfor_uka": 32979,
        # UKAS FAKTA, som `_ukefakta()` skriver dem, og de samme som ledd
        # for ukesiden (`ukefakta_med_navn()`).
        "fakta": ["Ingen tillatelser fikk ny eier.",
                  "Ingen lokaliteter endret status for fisk til stede."],
        "fakta_uke": [[nettsted._ledd("Ingen tillatelser fikk ny eier.")],
                      [nettsted._ledd("Ingen lokaliteter endret status for "
                                      "fisk til stede.")]],
    }
    f = {
        "herofoto": {"sted": "Bømlo", "kommune": "BØMLO",
                     "fotograf": "Endre Stedje",
                     "tjeneste": "Unsplash",
                     "po": "3", "po_navn": "Karmøy til Sotra",
                     "koder": []},
        "herobilder": nettsted.bildeadresser(),
        # DE TRE FLATENE, som `forsideflater()` skriver dem (16b).
        "flater": [
            {"etikett": "Havbruksfondet 2026", "url": "/fasiten/havbruksfondet-2026/",
             "tekst": "Hvor stor del av havbruksfondet hver av de 143 kommunene "
                      "får i 2026.\nLåst 12. oktober og 9. november, før "
                      "fordelingen er publisert.", "endring": None},
            {"etikett": "Brakklegging per produksjonsområde",
             "url": "/fasiten/brakklegging/", "endring": None,
             "tekst": "Hver uke låser vi et anslag for brakkleggingen i de 13 "
                      "produksjonsområdene.\nFørste svar kommer 28. desember."},
            {"etikett": "Denne uka i registrene", "url": "/endringer/2026-39/",
             "tekst": "", "endring": [
                 nettsted._ledd("Ny lokalitet: "),
                 nettsted._ledd("Oterneset", "/lokalitet/31397/", "lokalitet_navn"),
                 nettsted._ledd(" i Harstad.")]}],
        # UKAS FAKTA UTEN «INGEN …», som `bygg_forside()` skriver dem.
        "uke_fakta": [],
        # TALLBÅNDET: ukene på rad og hullene, som `arkivrekke()`.
        "arkiv": {"fra": "2026-08-17", "fra_rad": "2026-08-17", "paa_rad": 6,
                  "hull": []},
        "lokaliteter": 1782, "produksjonsomraader": 13, "selskaper": 481,
        "tillatelser": 2945, "luke_uker": 764,
        "lus_fra": "2012-01-02", "lus_til": "2026-08-17",
        "akva_dato": "2026-09-21", "akva_hentet": "2026-09-21T04:00:00+00:00",
        "eierskap_dato": "2026-09-21",

        "uke": uke,
        # SOM `_sammendrag()` SKRIVER DEM: tallet, og slagene på linja under.
        "sammendrag": [{"tekst": "38 endringer observert.\n"
                                 "Trafikklys og tillatelser."}],
        "forskriftslinje": None,
        "rader": [hendelse],
        "flere_rader": 804,
        "forrige_uke": "2026-38", "forrige_uke_vist": "uke 38, 2026",
        "uker_totalt": 5,
        # Utledet av `ukas_typer()`, som i bygget.
        "ukas_typer": nettsted.ukas_typer(uke),

        "snapshots": 6, "forste_snapshot": "2026-08-17",
        "siste_snapshot": "2026-09-21",

        "omraader": [omraade],
        # Utledet av `_tegnforklaring()` i bygget, av samme grunn som de
        # andre avledede leddene i fiksturen: en håndskrevet liste ville
        # sagt grønt om utledningen endret seg.
        "tegnforklaring": nettsted._tegnforklaring([omraade]),
        # Setningen om lokalitetene uten område, utledet av dataene —
        # se `nettsted.uten_omraade_tekst()`.
        "uten_omraade": nettsted.uten_omraade_tekst(
            {"1": {"prodomraade_kode": "4"},
             "2": {"prodomraade_kode": "", "plasseringstype": "Onshore"}}),
        "kart": {"bredde": 760, "hoyde": 870.4,
                 "omraader": [{"nr": "4", "navn": "Nordhordland til Stadt",
                               "farge_klasse": "lys-gul", "farge": "gul",
                               "antall": 137, "baner": ["M10 10L20 20Z"]}],
                 "mangler_geometri": [],
                 "land": ["M0 0L5 5L5 0Z"],
                 # GRADNETTET ER POLYLINJER — `d`, ikke `x`/`y`. I UTM
                 # krummer både breddegrader og lengdegrader.
                 "gitter": {"bredde": [{"d": "M0 200L760 198", "grad": 65,
                                        "etikett": "65°N",
                                        "etikett_x": 754, "etikett_y": 195.0}],
                            "lengde": [{"d": "M300 0L305 870", "x": 300.0,
                                        "grad": 10, "etikett": "10°Ø",
                                        "etikett_x": 306.0,
                                        "etikett_anker": "start"}],
                            "etikett_y_bunn": 862.4, "etiketter": True}},
        "i_omraade": 969,
        "runder": ["2018", "2020", "2022", "2024", "2026"],

        "uten_koordinater_antall": 0,
        "unntak": None,
    }
    f.update(overstyr)
    return nettsted._miljo().get_template("forside.html.j2").render(
        f=f,
        **_grunn(**{"jsonld": nettsted.jsonld_forside(f, nettsted.kildevilkaar()),
                    "attribusjon": nettsted.attribusjon(nettsted.FORSIDEKILDER),
                    "main_klasse": "fullbredde", **(grunn or {})}))


def test_forsiden_viser_ukas_fakta_og_typene_med_lenke():
    """Briefen: ukas viktigste endringer øverst. Faktasetningene er
    ukesidens, og typene lenker til typesidene med brikkenes tall.

    FRA 16b UTEN «INGEN …»: en slik linje står aldri først og vises bare
    på ukessiden. Til 23.11.2026 var «Ingen tillatelser fikk ny eier.»
    forsidens første linje om uka."""
    flat = " ".join(_forside().split())
    assert "Ingen tillatelser fikk ny eier." not in flat
    assert '<ul class="uke-fakta">' not in flat, "ingen fakta igjen, ingen liste"
    med = " ".join(_forside(uke_fakta=["Kapasiteten endret seg på 7 tillatelser."]).split())
    assert "<li>Kapasiteten endret seg på 7 tillatelser.</li>" in med
    assert 'href="/endringer/2026-39/trafikklys/"' in flat
    assert '<span class="typestolpe-tall">4</span>' in flat


def test_forsiden_merker_ingenting_som_navn():
    """Forsiden viser ingen selskapsnavn, og da skal vakten ikke finne
    noe merket som navn heller. En klasse med ORDET «navn» eller «eier»
    er en navnemerking for `publiseringsvakt.navn_i()`, også som ledd i
    et sammensatt klassenavn. MÅLT 08.10.2026: `typestolpe-navn` på
    typestolpene ga fem `ukjent_navn` («Tillatelse», «Fisk til stede» …)
    og rød port."""
    import publiseringsvakt as vakt
    assert vakt.navn_i(_forside()) == []


def test_ukas_typer_er_de_som_teller_storst_forst():
    uke = {"slug": "2026-41", "typer": [
        dict(k, antall={"tillatelse": 47, "biomasse": 12,
                        "selskap": 59, "felt_ny": 80}.get(k["id"], 0))
        for k in nettsted.ENDRINGSTYPER]}
    typer = nettsted.ukas_typer(uke)
    assert [k["id"] for k in typer] == ["tillatelse", "biomasse"], (
        "selskapsdata er egen del, og felt som kom telles ikke")
    assert typer[0]["andel"] == 100.0
    assert typer[0]["url"] == "/endringer/2026-41/tillatelse/"
    assert nettsted.ukas_typer(None) == []


def test_forsiden_svarer_paa_de_tre_tingene():
    """Hva er dette, hva har skjedd, kan jeg stole på det."""
    html = " ".join(_forside().split())
    # H1 FRA TEKSTEN i 16b (23.11.2026) OG INGRESSEN FRA R1c (03.12.2026),
    # Heines ord. Den første linja hans er to setninger og står som to
    # avsnitt uten luft imellom; se `test_heroens_avsnitt_...` under.
    assert '<h1 class="hero-losen">Norsk havbruk, uke for uke</h1>' in html
    assert ('<p class="hero-tagline">Registrene viser bare hvordan det er nå.</p> '
            '<p class="hero-tagline hero-tagline--fortsetter">Vi tar vare på hver '
            'uke, så du ser hva som har endret seg på hvert anlegg og hos hvert '
            'selskap.</p> '
            '<p class="hero-tagline">Vi låser anslag før svaret er kjent, og viser '
            'etterpå hvordan det gikk, også når vi bommer.</p>') in html
    # ORDENE LESEREN IKKE HAR (BRIEF, tekstreglene) sto her til 03.12.2026.
    for ord_ in ("sjekksum", "tidsstempel", "forsegler"):
        assert ord_ not in html, ord_
    assert "Registrene viser nå. Vi tar vare på før." not in html
    # «ÅPENT» ER FJERNET 24.09.2026. Ordet påsto noe om tilgangen som
    # ikke er avgjort: grensen mellom fri gjenbruk og avtalt uttrekk står
    # som utkast (2026-09-22-gratis-mot-betalt-grense.md), og
    # Gjenbruk-seksjonen ble tatt av /om/ av samme grunn.
    assert "Et uavhengig arkiv over offentlige data" in html
    assert "åpent arkiv" not in html
    assert "Heine Valø Nordbøe" in html
    assert "github.com/heinenordboe-cloud/havbruk-radar" in html
    for lenke in ("/lokalitet/", "/produksjonsomrade/", "/selskap/",
                  "/om/", "/endringer/"):
        assert f'href="{lenke}"' in html


def test_forsiden_leder_med_uka_og_saa_arkivtallene():
    """Bevegelsen er produktet. «Denne uka» skal stå FØR alt annet
    innhold, over bretten på 1440x900.

    REKKEFØLGEN ER BRIEFENS TABELL fra 08.10.2026: hero → uka →
    arkivtall → kysten → følg med. (Fra 27.09 sto arkivtallene sist;
    tabellen «Sider og jobb» setter dem først av det som står lenger
    ned, som svaret på «kan jeg stole på det».)
    """
    html = _forside()
    assert html.index('id="uka"') < html.index('arkivlinje')
    assert html.index('arkivlinje') < html.index('id="kysten"')
    assert html.index('id="kysten"') < html.index('id="folg"')
    flat = " ".join(html.split())
    # TRE TALL, OG DE ER IKKE DET SAMME. `antall` er overskriftstallet
    # UTENOM selskapsdata; `antall_rader` er alle radene i uka. De
    # skilles fra 23.09.2026, fordi 402 av 440 var løpende
    # registervedlikehold — se `nettsted.EGEN_DEL`.
    assert "<p>38 endringer observert.</p>" in flat
    assert '<p class="sammendrag-bi">Trafikklys og tillatelser.</p>' in flat
    # ÉN LENKE VIDERE. Uka står i overskriften over, ikke i lenka (R1c).
    assert flat.count('class="videre"') == 1
    assert 'href="/endringer/2026-39/">Se alle endringene →</a>' in flat


def test_uka_staar_en_gang_i_ukeblokka():
    """R1b punkt 2 og R1c punkt 4. Til 03.12.2026 sto «uke 49, 2026» fire
    ganger i blokka: i overskriften, alene på linja under, i første
    setning og i lenka nederst."""
    html = _forside()
    blokk = re.search(r'<section class="ark seksjon" id="uka".*?</section>', html,
                      re.S).group(0)
    synlig = " ".join(re.sub(r"<[^>]+>", " ", blokk).split())
    assert synlig.count("uke 39, 2026") == 1, synlig
    # Den ene står i overskriften, og maskinen får uka der.
    assert ('<h2 id="uka-tittel">Endringer i '
            '<time datetime="2026-W39">uke 39, 2026</time></h2>') in " ".join(blokk.split())
    assert "Observert 21. september 2026, endringer siden 14.–15. september" in synlig


def test_kildelinja_sier_naar_og_hvor_uten_sjekksum():
    """«Sist oppdatert [dato] · Slik samler vi inn» (Heines tekst, R1c).
    Sjekksummen er ikke slettet: den står i «Siter denne uka» på ukessiden."""
    flat = " ".join(_forside().split())
    assert ('<p class="arkivnote uke-proveniens"> Sist oppdatert '
            '<time datetime="2026-09-21">21. september 2026</time> '
            '· <a href="/om/#innsamling">Slik samler vi inn</a> </p>') in flat
    assert "sjekksum" not in flat.lower()
    assert "Siste henting" not in flat
    uke_mal = (Path(__file__).resolve().parents[1] / "maler"
               / "endringer-uke.html.j2").read_text(encoding="utf-8")
    assert "sjekksum {{ siter.sjekksum[:8] }}" in uke_mal, "summen står ingen steder"


def test_heroens_og_flatenes_avsnitt_er_innenfor_grensa():
    """Avsnittsgrensa gjelder heroen også (`publiseringsvakt.avsnittsfunn`
    leser hele <body>). Heines første linje er 136 tegn og står som to
    avsnitt; flatene har ett avsnitt per setning."""
    import publiseringsvakt
    html = " ".join(_forside().split())
    hero = re.findall(r'<p class="hero-tagline[^"]*">(.*?)</p>', html)
    assert len(hero) == 3
    flate = re.search(r'<section class="ark flater".*?</section>', html).group(0)
    avsnitt = re.findall(r"<p>(.*?)</p>", flate)
    assert avsnitt[:4] == [
        "Hvor stor del av havbruksfondet hver av de 143 kommunene får i 2026.",
        "Låst 12. oktober og 9. november, før fordelingen er publisert.",
        "Hver uke låser vi et anslag for brakkleggingen i de 13 produksjonsområdene.",
        "Første svar kommer 28. desember."]
    for tekst in hero + avsnitt:
        ren = re.sub(r"<[^>]+>", "", tekst)
        assert len(ren) <= publiseringsvakt.AVSNITTSGRENSE, ren


def test_kartdelen_er_en_linje_og_resten_bak_et_klikk():
    """Til 03.12.2026 sto fire avsnitt forbehold under tabellen. Ingenting
    er slettet: de står i en lukket <details> rett under linja."""
    flat = " ".join(_forside().split())
    assert ('<p class="dekningsnote">Gjelder laks og ørret i sjø: '
            '969 lokaliteter.</p> <details class="forklaring dekning"> '
            '<summary>Hvorfor ikke alle 1 782?</summary>') in flat
    inni = re.search(r'<details class="forklaring dekning">(.*?)</details>', flat).group(1)
    assert "969 av 1 782 lokaliteter ligger i et produksjonsområde." in " ".join(
        re.sub(r"<[^>]+>", " ", inni).split())
    for setning in nettsted.uten_omraade_tekst(
            {"1": {"prodomraade_kode": "4"},
             "2": {"prodomraade_kode": "", "plasseringstype": "Onshore"}}).split("\n"):
        assert f'<p class="dekningsnote">{setning}</p>' in inni, setning
    # Utenfor <details> står bare den ene linja.
    utenfor = flat.replace(inni, "")
    assert utenfor.count('class="dekningsnote"') == 1


def test_foelg_med_slutter_med_kontaktlinja():
    """Heines tekst (R1c). Adressen er `nettsted.kontakt` i config.yml; uten
    den står ingen linje, og ingen tom lenke."""
    med = " ".join(_forside(grunn={"kontakt": "kontakt@kystloggen.no"}).split())
    folg = re.search(r'<section class="ark seksjon" id="folg".*?</section>', med).group(0)
    assert folg.endswith('<p class="folg-kontakt">Spørsmål eller tips: '
                         '<a href="mailto:kontakt@kystloggen.no">kontakt@kystloggen.no</a>'
                         '</p> </section>')
    uten = " ".join(_forside().split())
    assert "Spørsmål eller tips" not in uten
    assert 'href="mailto:"' not in uten


def test_uka_paa_forsiden_er_to_setninger_og_en_lenke():
    """Tabellen, brikkene og tidslinja er ute av forsiden.

    HVER AV DE TRE GIKK TIL SITT STED, og prøven sier hvilket:

      typemerkene  fantes fra før på ukessiden og på /sok/
      tabellen     `#endringer-uke` finnes fra før på ukessiden, med
                   ALLE radene og ikke åtte av dem
      tidslinja    fantes BARE på forsiden, og er FLYTTET til
                   ukessiden — ikke slettet

    Markupkontrakten er sjekket før tabellen ble fjernet: `id` på hver
    tabell er et stabilt anker, og `#endringer-uke` er bundet til
    ukessiden. Se 2026-09-19-markup-er-en-kontrakt.md.
    """
    html = _forside()
    assert 'id="endringer-uke"' not in html, "tabellen står igjen"
    assert 'class="typemerker"' not in html, "brikkene står igjen"
    assert 'class="tidslinje"' not in html, "tidslinja står igjen"

    uke_mal = (Path(__file__).resolve().parents[1] / "maler"
               / "endringer-uke.html.j2").read_text(encoding="utf-8")
    assert 'id="endringer-uke"' in uke_mal, "ankeret er borte fra begge"
    assert 'class="tidslinje"' in uke_mal, "tidslinja ble slettet, ikke flyttet"

    # HØYST TO SETNINGER fra R1c (03.12.2026): setningen om selskapsdata
    # på ukessiden er ute. Kuttet skjer i `bygg_forside`, ikke i malen.
    assert nettsted.FORSIDESETNINGER == 2
    tre = [{"tekst": f"Setning {i}."} for i in range(3)]
    assert len(tre[:nettsted.FORSIDESETNINGER]) == 2


def test_en_endringstype_uten_endringer_har_ingen_brikke_paa_ukesiden():
    """EN TYPE MED NULL HAR INGEN BRIKKE fra R1c (03.12.2026).

    Til da sto hver type der, også de med 0: dempet, som et `<span>` med
    `aria-disabled`. Begrunnelsen var at et tall man bare ser når det er
    noe der, er et tall ingen kjenner normalverdien til. MÅLT 03.12.2026
    over de 15 ukene: mellom fem og ni brikker med 0 per uke, og uke 49
    hadde sju ved siden av fire med tall. Nullene står fortsatt, i
    tabellen på /endringer/ med en kolonne per type.

    Malen granskes her. `test_ingen_brikke_viser_null` i test_ukas_tall
    måler det på hver bygget ukeside og typeside.
    """
    mal = (Path(__file__).resolve().parents[1] / "maler"
           / "endringer-uke.html.j2").read_text(encoding="utf-8")
    assert 'class="typemerker"' in mal
    # Med rader: en lenke til typens egen side. Uten: ingenting.
    assert "{% for k in u.typer if k.antall %}" in mal
    assert '/endringer/{{ u.slug }}/{{ k.id }}/' in mal
    assert "typemerke--tom" not in mal
    assert "aria-disabled" not in mal
    # Hver type i tabellen har et navn å vise.
    for slag in nettsted.ENDRINGSTYPER:
        assert slag["navn"], slag["id"]


def test_typelenkene_er_stier_og_ikke_sporrestrenger():
    """En spørrestreng gjør identiteten til et argument, og en statisk
    side har ingenting som leser den. Se 2026-09-16-url-struktur.md."""
    html = _forside()
    assert "?type=" not in html
    assert "?uke=" not in html
    assert "?q=" not in html


def test_kartet_er_statisk_uten_tjeneste_og_uten_js():
    """Kartet skal virke om ti år uten at noen fornyer en nøkkel."""
    html = _forside()
    assert "<svg" in html and "viewBox" in html
    # JSON-LD-en og det ene skriptet — se
    # `test_javascript_er_en_forbedring_og_ikke_en_avhengighet`.
    # KARTET tegnes ikke av noen av dem: hver koordinat står i `d`.
    assert html.count("<script") == 2
    assert 'type="application/ld+json"' in html
    assert 'src="/kystloggen.js" defer' in html
    for forbudt in ("tile", "mapbox", "openstreetmap", "leaflet",
                    "googleapis", "unpkg", "http://", "fetch("):
        assert forbudt not in html.lower(), forbudt


def test_heroen_er_et_foto_vi_hoster_selv():
    """Regelen har stått gjennom tre heroer: INGENTING I HEROEN HENTES
    FRA EN TREDJEPART.

    Den gjaldt et Unsplash-fotografi 22.09.2026, et kart 26.09, og et
    annet Unsplash-fotografi 27.09. Kravet er det samme hver gang — en
    absolutt adresse på vårt eget domene, ingen CDN, ingen karttjeneste.

    ORDET «unsplash» SKAL IKKE STÅ I MARKUPEN som en adresse, men det
    står som TEKST i bildeteksten: «Foto: Endre Stedje / Unsplash». De
    to er ikke det samme, og prøven skiller dem — den ser etter verten,
    ikke etter navnet.
    """
    html = _forside()
    hero = html[html.index("<header"):html.index("</header>")]
    assert "images.unsplash.com" not in hero
    assert "unsplash.com/" not in hero
    assert "/kart/norge.svg" not in html, "kartheroen er borte"
    # De tre breddene, alle fra vår egen rot, med innholdshash i navnet
    # (12.10.2026). Det faste navnet står ikke i siden lenger.
    adresser = nettsted.bildeadresser()
    for bredde in (800, 1600, 2400):
        assert adresser[f"hero-{bredde}.jpg"] in hero, bredde
        assert f'/bilde/hero-{bredde}.jpg' not in hero, bredde
    # Navngivingen står som tekst.
    assert "Foto: Endre Stedje / Unsplash" in hero
    # Ingen ekstern vert i heroen i det hele tatt.
    assert "//" not in hero.replace("https://www.kartverket.no", "") \
        or "http" not in hero.replace("https://www.kartverket.no", "")


def test_stedet_i_bildeteksten_lenker_til_omraadet_registeret_oppgir():
    """Bømlo lenker til produksjonsområdet KOMMUNEN LIGGER I, og koden
    er slått opp i registeret — ikke skrevet i malen.

    Målt 27.09.2026: Bømlo har 41 lokaliteter, 16 i PO 3 og 25 uten
    kode. Ett område, altså entydig, altså en lenke.
    """
    html = _forside()
    hero = html[html.index("<header"):html.index("</header>")]
    assert '<a href="/produksjonsomrade/3/">Bømlo</a>' in hero, hero[-800:]


def test_kartet_har_tittel_og_beskrivelse_for_skjermleser():
    """`role="img"` og en ETIKETT som sier hva kartet viser.

    `aria-labelledby` sto her til 26.09.2026 og er byttet mot
    `aria-label`: den første slår den andre i navneutregningen, og en
    side med begge har én av dem som ikke gjør noe. `<title>` og
    `<desc>` blir stående — de er det en som åpner SVG-en alene får.
    """
    html = _forside()
    # GRUPPE OG IKKE BILDE fra 24.11.2026 (16b, 6b): områdene er lenker,
    # og `img` skjuler dem for en skjermleser (axe: nested-interactive).
    assert re.search(r'<svg class="kystkart"[^>]*role="group"', html)
    assert 'aria-label="Kart over' in html
    assert '<title id="kysttittel">' in html
    assert '<desc id="kystbeskrivelse">' in html


def test_lokalitet_uten_posisjon_far_setningen_og_ingen_kart():
    """En lokalitet uten koordinater skal ikke felle noe. Siden sier
    det, med datoen for øyeblikksbildet.

    TILFELLET ER 12260 JUVIKA, slik Akvakulturregisteret viste den
    24.08.2026 — 28 felt, produksjonsområde 5, Molde, 780 tonn. Den er
    borte fra registeret i dag, og den HADDE posisjon den dagen: ingen
    lokalitet i noen av de seks øyeblikksbildene våre mangler
    koordinater. Tilfellet er derfor en ekte rad med de to
    posisjonsfeltene tatt ut, ikke et oppdiktet nummer — verdiene
    rundt er kildens egne, så sida rendres av noe som faktisk har
    stått i registeret.

    DATOEN HØRER MED I SETNINGEN. «Registeret oppgir ingen posisjon»
    uten et tidspunkt er en påstand om registeret for all framtid; med
    øyeblikksbildets dato er den en påstand om hva vi så, den dagen vi
    så det.
    """
    html = _side(loknr="12260", tittelnavn="Juvika", navn="JUVIKA",
                 kommune="MOLDE", akva_dato="2026-08-24",
                 posisjonskart=None)
    assert "data-kart" not in html, "kart tegnet uten posisjon"
    assert re.search(
        r"Registeret oppgir ingen posisjon for denne lokaliteten per\s*"
        r'<time datetime="2026-08-24">24\. august 2026</time>\.', html), \
        "setningen mangler, eller datoen står ikke i den"


def test_lokaliteten_langt_fra_kysten_far_kart_som_alle_andre():
    """Sperren sto her 26.09.2026, én dag, og er borte.

    Den nektet kart til lokaliteter mer enn 10 km fra nærmeste
    kystkontur. `verktoy/kartfasit.py` målte de tre den traff mot N500
    Arealdekke: 0,05, 0,20 og 0,37 % feilmalte piksler, alle innenfor
    to piksler av en kystlinje. Kartene var riktige, og sperren fjernet
    dem.

    Prøven står igjen motsatt vei: en lokalitet langt fra sjøen skal få
    kart som alle andre, og setningen om kystbeltet skal ikke finnes.
    """
    import kart
    html = _side(posisjonskart=kart.posisjonskart("58.6317", "6.1633"))
    assert "data-kart" in html
    assert "utenfor kystbeltet" not in html
    assert "58°37,9′ N, 6°09,8′ Ø" in html
    # POSISJONEN ER REGISTERETS PÅSTAND, merket som en (fra 20.10.2026).
    # «posisjon fra Akvakulturregisteret» sto som en setning i
    # bildeteksten; nå er det herkomstlinja og merkingen som sier det.
    assert re.search(r'<figcaption data-kilde="akvakultur" data-gjelder="\d{4}-\d{2}-\d{2}"',
                     html)


def test_hvert_kart_har_rolle_og_etikett():
    """Punkt 7: hvert kart sier hva det viser.

    Merket er `data-kart`, som porten også leser — ett attributt, to
    krav, og ingen liste over hvilke klasser et kart kan ha.
    """
    import re
    for navn, html in (("forside", _forside()),
                       ("lokalitet", _side()),
                       ("omraade", _po())):
        for m in re.finditer(r"<svg\b[^>]*\bdata-kart\b[^>]*>", html):
            tagg = m.group(0)
            # `group` der kartet har lenker eller punkter som kan nås
            # (forsiden og lokalitetssiden fra 16b), ellers `img`.
            assert re.search(r'role="(img|group)"', tagg), f"{navn}: kart uten role"
            assert "aria-label=" in tagg, f"{navn}: kart uten aria-label"


def test_et_kart_med_lenker_er_en_gruppe_og_ikke_et_bilde():
    """16b, rettinger 7: en SVG med `<a>` inni har `role="group"`, ellers
    skjuler `img` lenkene for en skjermleser (axe: nested-interactive).
    Gjelder hvert kart, også minikartet i margen, med og uten `data-kart`.
    Minikartet på områdesiden har lenker til de andre områdene; et kart
    uten lenker er fortsatt et bilde."""
    import re
    sett = 0
    for navn, html in (("forside", _forside()), ("lokalitet", _side()),
                       ("omraade", _po())):
        for m in re.finditer(r"(<svg\b[^>]*>)(.*?)</svg>", html, re.S):
            if "<a " not in m.group(2) and "<a\n" not in m.group(2):
                continue
            sett += 1
            assert 'role="group"' in m.group(1), f"{navn}: {m.group(1)[:120]}"
    assert sett >= 3, sett


def test_omradene_er_lenker_i_kartet_ogsaa_uten_js():
    """Uten JavaScript er kartet et bilde. `<a>` inne i SVG-en gjør det
    til navigasjon uansett."""
    html = _forside()
    assert '<a href="/produksjonsomrade/4/"' in html
    assert 'aria-label="Produksjonsområde 4 Nordhordland til Stadt, gul' in html


def test_setningen_om_koordinater_skrives_ikke_ved_null():
    """Et tall man bare ser når det er galt, er et tall ingen kjenner
    normalverdien til."""
    flat = " ".join(_forside().split())
    # VED NULL SKRIVES SETNINGEN IKKE, fra 24.09.2026. Regelen om at et
    # tall skal stå også når det er null gjelder et tall man kan følge
    # over tid; dette er en SETNING om en mangel, og den pekte på en
    # liste som ved null er tom. Tallet står i byggeloggen hver kjøring.
    assert "mangler koordinater" not in flat
    assert 'href="/lokalitet/#akvakultur-uten-koordinater"' not in flat


def test_arkivtallet_skjuler_ikke_at_det_er_lite():
    """Seks øyeblikksbilder er seks uker, og et arkiv som later som det
    er eldre enn det er, er verdiløst den dagen noen sjekker."""
    flat = " ".join(_forside().split())
    # «Henting», ikke «øyeblikksbilde» (tekstreglene 20.10.2026: ordet står
    # bare i siteringsformatet).
    # Fra 16b: ukene PÅ RAD og startdatoen, ikke «uker arkivert». Ordene
    # er Heines fra R1c (03.12.2026): «uten opphold, siden».
    assert ('<li><strong>6</strong> uker på rad uten opphold, siden '
            '<time datetime="2026-08-17">17. august 2026</time></li>') in flat
    assert "uker arkivert" not in flat
    # Et opphold står som et opphold, i eget ledd, med samme ord.
    med_hull = " ".join(_forside(arkiv={
        "fra": "2026-08-17", "fra_rad": "2026-09-14", "paa_rad": 4,
        "hull": ["uke 37, 2026"]}).split())
    assert ('<li class="arkivhull">Opphold i uke 37, 2026, i arkivet siden '
            '<time datetime="2026-08-17">17. august 2026</time></li>') in med_hull
    assert "4</strong> uker på rad uten opphold, siden" in med_hull
    # LUSETALLENE: året serien begynner, og hele datoen til maskinen.
    assert ('<li><strong>764</strong> uker med lusetall, siden '
            '<time datetime="2012-01-02">2012</time></li>') in flat


def test_ukesbrevskjemaet_er_ikke_bygget_og_star_derfor_ikke_der():
    """Et skjema som poster til en adresse ingen lytter på, er verre
    enn ingen: det ser ut som en vei inn."""
    html = _forside()
    assert "/ukesbrev/" not in html
    assert 'method="post"' not in html.lower()
    # Feedene er det som FAKTISK finnes, og de står.
    assert "/endringer/feed.xml" in html


# ---- indekssidene -----------------------------------------------------
#
# Flate lister, ingen paginering: dette er sidene en crawler og en
# språkmodell følger for å finne alt annet, og en paginert liste er en
# liste der side 14 aldri blir lest.

def test_selskapsindeksen_utelater_personeier_MEN_sier_det():
    """Utelatelsen er aldri stille. Se `personeier()`."""
    from types import SimpleNamespace

    felles = SimpleNamespace(
        tillatelser_per_eier={"954744469": ["H-FJ-0018"],
                              "912345678": ["N-T-0001"]},
        eierskap={"H-FJ-0018": {"eier_type": "JointlyOwnedShippingCompany",
                                "eier_navn": "NOE ANS", "lokaliteter": "11593"},
                  "N-T-0001": {"eier_type": "LimitedLiabilityCompany",
                               "eier_navn": "TESTLAKS AS",
                               "lokaliteter": "10001"}},
        enhet={"912345678": {}}, eierskap_dato="2026-09-14",
        akva={}, akva_dato="2026-09-14", dekning_fra=[], registerendringer={})

    d = nettsted.bygg_selskapsindeks(felles)
    assert [r["orgnr"] for r in d["rader"]] == ["912345678"]
    assert d["personeiere"] == 1

    html = nettsted._miljo().get_template("indeks-selskap.html.j2").render(
        d=d, **_grunn("lokalitet"))
    flat = " ".join(html.split())
    assert "1 eier er privatperson og vises ikke" in flat
    assert "954744469" not in html


def test_selskapsindeksens_hoyrespalte_rangerer_bare_tonn_og_aldri_en_person():
    """Kapasitet i ulike enheter kan ikke legges sammen; tillatelsene i
    andre enheter telles og noten sier det. En personeier er ikke i
    indeksens rader og kan derfor ikke stå blant de største, uansett
    hvor stor (regel 3)."""
    from types import SimpleNamespace

    felles = SimpleNamespace(
        tillatelser_per_eier={"954744469": ["P-1"], "912345678": ["A-1", "A-2"],
                              "923456789": ["B-1"]},
        eierskap={
            "P-1": {"eier_type": "JointlyOwnedShippingCompany",
                    "eier_navn": "NOE ANS", "lokaliteter": "",
                    "kapasitet": "99999", "kapasitet_enhet": "TN"},
            "A-1": {"eier_type": "LimitedLiabilityCompany", "eier_navn": "ALFA AS",
                    "lokaliteter": "", "kapasitet": "780", "kapasitet_enhet": "TN"},
            "A-2": {"eier_type": "LimitedLiabilityCompany", "eier_navn": "ALFA AS",
                    "lokaliteter": "", "kapasitet": "12", "kapasitet_enhet": "DA"},
            "B-1": {"eier_type": "LimitedLiabilityCompany", "eier_navn": "BETA AS",
                    "lokaliteter": "", "kapasitet": "3120", "kapasitet_enhet": "TN"}},
        enhet={}, eierskap_dato="2026-09-14",
        akva={}, akva_dato="2026-09-14", dekning_fra=[], registerendringer={})
    m = nettsted.bygg_selskapsindeks(felles)["marg"]
    assert [(r["tekst"], r["antall"]) for r in m["tonn"]] == [
        ("Beta AS", 3120.0), ("Alfa AS", 780.0)]
    assert m["andre_enheter"] == 1
    assert m["vindu"] is None, "ingen dekning: ingen påstand om fire uker"


def test_ukediagrammet_har_en_skala_per_rad_og_eldste_uke_til_venstre():
    """Én skala per rad: den høyeste stolpen er radens største uke, og en
    uke med noe er aldri null piksler. En type uten endringer er ikke en
    rad. Ukene står eldst til venstre, motsatt av tabellen."""
    def uke(vist, **n):
        return {"vist": vist, "typer": [{"id": k["id"], "antall": n.get(k["id"], 0)}
                                        for k in nettsted.ENDRINGSTYPER]}
    uker = [uke("uke 41", selskap=750, eierskap=1),   # nyeste først, som ellers
            uke("uke 40", eierskap=2)]
    d = nettsted.ukediagram(uker)
    rader = {r["id"]: r for r in d["rader"]}
    assert set(rader) == {"eierskap", "selskap"}
    assert [s["uke"] for s in rader["eierskap"]["soyler"]] == ["uke 40", "uke 41"]
    assert [s["h"] for s in rader["eierskap"]["soyler"]] == [20, 10]
    assert [s["h"] for s in rader["selskap"]["soyler"]] == [0, 20]
    assert rader["selskap"]["sum"] == 750
    assert (d["forste"], d["siste"]) == ("uke 40", "uke 41")
    assert nettsted.ukediagram([])["rader"] == []


def _indeksfelles(n):
    from types import SimpleNamespace
    return SimpleNamespace(
        akva={str(10000 + i): {"navn": f"L{i}", "kommune": "K",
                               "fylke": "F", "prodomraade_kode": "",
                               "arter": "SALMON",
                               "breddegrad": f"{60 + i / 100:.2f}",
                               "lengdegrad": "5.0"} for i in range(n)},
        akva_dato="2026-09-14", akva_hentet="2026-09-14T04:00:00+00:00")


def test_en_kort_indeks_staar_paa_en_side():
    d = nettsted.bygg_lokalitetsindeks(_indeksfelles(50))
    assert d["antall"] == 50
    assert d["uten_po"] == 50
    html = nettsted._miljo().get_template("indeks-lokalitet.html.j2").render(
        d=d, **_grunn("lokalitet"))
    # RADLENKENE, ikke alle lenker til /lokalitet/: én per nummer.
    assert len(re.findall(r'<a href="/lokalitet/\d+/"', html)) == 50
    assert 'class="sidenav"' not in html
    assert d["uten_koordinater_antall"] == 0


def test_fordelingen_maaler_stolpen_mot_den_storste():
    rader = nettsted.fordeling([("a", "", 50, "50"), ("b", "/b/", 200, "200"),
                                ("c", "", 0, "0")])
    assert [r["andel"] for r in rader] == [25.0, 100.0, 0.0]
    assert [r["tekst"] for r in rader] == ["a", "b", "c"], "rekkefølgen er sidens"
    assert nettsted.fordeling([]) == []


def test_lokalitetsindeksen_har_hoyrespalta_med_kart_og_arter():
    """Høyrespalta, stil.css avsnitt 11b: minikartet med hver lokalitet,
    og fordelingen per art. Ingen per område når ingen ligger i et."""
    felles = _indeksfelles(5)
    felles.akva["10000"]["arter"] = "OTHER_FISH; SALMON"
    d = nettsted.bygg_lokalitetsindeks(felles)
    assert d["marg"]["kart"]["tegnet"] == 5
    assert [(r["tekst"], r["antall"]) for r in d["marg"]["per_art"]] == [
        ("Laks", 5), ("Annen fisk", 1)]
    assert d["marg"]["flere_arter"] == 1
    html = nettsted._miljo().get_template("indeks-lokalitet.html.j2").render(
        d=d, **_grunn("lokalitet"))
    flat = " ".join(html.split())
    assert 'class="med-marg"' in html and 'class="marg"' in html
    assert 'class="mini-prikker"' in html
    assert "5 av 5 lokaliteter tegnet" in flat
    assert "Per produksjonsområde" not in html
    # Hovedspalta før høyrespalta: på telefon kommer lista først.
    assert html.index('id="akvakultur-alle"') < html.index('class="marg"')


def test_omraadeindeksens_kart_har_tabellens_farge():
    """Kartet ved tabellen fylles med nyeste fastsatte runde, som
    «Farge»-kolonnen — ikke med registerets farge nå, som forsidens. Et
    område uten farge i runden er stiplet. Hvert område er en lenke."""
    rader = [{"nr": str(i), "navn": f"Område {i}", "lokaliteter": i,
              "siste_runde": "2026", "farge": "gul" if i != 2 else "ikke oppgitt",
              "farge_felt": "farge", "farge_klasse": "lys-gul" if i != 2 else "",
              "lesemaate_tekst": nettsted.LESEMAATE["ordrett"]}
             for i in range(1, 14)]
    d = {"rader": rader, "antall": 13, "kart": nettsted.kart.minikart(),
         "akva_dato": "2026-10-05", "uten_po": 0, "uten_omraade": ""}
    html = nettsted._miljo().get_template(
        "indeks-produksjonsomrade.html.j2").render(d=d, **_grunn("produksjonsomrade"))
    lenker = re.findall(r'<a href="/produksjonsomrade/(\d+)/"\s+aria-label="([^"]+)">', html)
    assert len(lenker) == 13
    assert ("4", "Produksjonsområde 4 Område 4, gul") in lenker
    kartet = html[html.index('class="mini-omraader"'):html.index('class="mini-land"')]
    assert kartet.count('class="lys-gul"') >= 12
    assert 'class="omraade--skravert"' in kartet
    assert html.index('id="trafikklysvedtak-alle"') < html.index('class="marg"')


def test_indeksen_deles_og_hver_side_lenker_til_alle_de_andre(tmp_path, monkeypatch):
    """BRIEF.md: ingen indeksside over 10 000 px på 390. Den flate lista
    var 525 434. Innvendingen mot paginering — at de siste sidene ikke
    blir lest — møtes ved at hver side lenker til ALLE de andre, med
    spennet den dekker."""
    felles = _indeksfelles(nettsted.INDEKS_PER_SIDE * 2 + 5)
    data = nettsted.bygg_lokalitetsindeks(felles)
    monkeypatch.setattr(nettsted, "_grunnkontekst",
                        lambda *a, **k: _grunn("lokalitet"))
    filer = nettsted._skriv_indeks(
        tmp_path, "lokalitet", "indeks-lokalitet.html.j2", data,
        "T", "B", ("akvakultur",), felles, nokkel="loknr")
    assert [f.relative_to(tmp_path).as_posix() for f in filer] == [
        "lokalitet/index.html", "lokalitet/side/2/index.html",
        "lokalitet/side/3/index.html"]
    sider = [f.read_text(encoding="utf-8") for f in filer]
    rader = [len(re.findall(r'<th scope="row"><a href="/lokalitet/\d+/"', s))
             for s in sider]
    assert rader == [100, 100, 5]
    urler = ["/lokalitet/", "/lokalitet/side/2/", "/lokalitet/side/3/"]
    for i, s in enumerate(sider):
        for j, url in enumerate(urler):
            if i != j:
                assert f'<a href="{url}">' in s, (i, url)
        assert 'aria-current="page">' in s
    assert 'rel="next"' in sider[0] and 'rel="prev"' not in sider[0]
    # Teksten, ikke markupen: hvert ytterpunkt i spennet har sitt eget
    # element, så spennet bare brytes ved tankestreken.
    assert "10200–10204" in re.sub(r"<[^>]+>", "", sider[0])
    # Regnskapet over lokaliteter uten koordinater står på første side,
    # der ankeret alltid har stått.
    assert 'id="uten-koordinater"' in sider[0]
    assert 'id="uten-koordinater"' not in sider[1]


def test_lokaliteter_uten_koordinater_star_paa_indeksen():
    """Lista lå på forsiden ved siden av punktkartet den forklarte.
    Kartet er byttet ut med områdekartet, og et punkt som mangler skal
    fortsatt ikke bare forsvinne — se docs/REGEL-UENIGE-KILDER.md.

    ANKERET ER DET SAMME som før flyttingen. Et anker er en URL, og den
    flytter ikke på seg fordi siden gjorde det."""
    from types import SimpleNamespace

    felles = SimpleNamespace(
        akva={"10001": {"navn": "MED", "kommune": "K", "fylke": "F",
                        "prodomraade_kode": "", "arter": "SALMON",
                        "breddegrad": "60.0", "lengdegrad": "5.0"},
              "10002": {"navn": "UTEN", "kommune": "K", "fylke": "F",
                        "prodomraade_kode": "", "arter": "SALMON",
                        "breddegrad": "", "lengdegrad": "5.0"}},
        akva_dato="2026-09-14")
    d = nettsted.bygg_lokalitetsindeks(felles)
    assert d["uten_koordinater_antall"] == 1
    assert [r["loknr"] for r in d["uten_koordinater"]] == ["10002"]

    html = nettsted._miljo().get_template("indeks-lokalitet.html.j2").render(
        d=d, **_grunn("lokalitet"))
    assert 'id="akvakultur-uten-koordinater"' in html
    assert "mangler posisjon i registeret:" in " ".join(html.split())
    # Prøven ser etter pagineringsKONTROLLER, ikke etter ordet: sida
    # forklarer selv at den IKKE er paginert, og en prøve på ordet felte
    # sin egen begrunnelse.
    for kontroll in ('rel="next"', 'rel="prev"', "?side=", "?page=",
                     "&side=", "&page="):
        assert kontroll not in html.lower(), kontroll


# ---- om-siden ---------------------------------------------------------
#
# Den eneste siden som skrives for et menneske som lurer på om det kan
# stole på dette. Den svarer med tall og datoer, ikke med forsikringer.

def _om(**overstyr) -> str:
    om = {
        "lokaliteter": 1782, "med_eier": 1717, "dekning": 96.35,
        "uten_eier": 65, "uten_eier_med_tillatelse": 62,
        "uten_tillatelse_noe_sted": 3,
        "kilder": [
            {"navn": "akvakultur", "lisens": "NLOD",
             "hjemmel": "fiskeridir.no", "lest": "25.08.2026",
             "attribusjon": ["Kilde: Fiskeridirektoratet"],
             "ubelagt": False, "publiseres": True},
            {"navn": "ekspertgruppen", "lisens": "ikke dokumentert",
             "hjemmel": "ingen funnet", "lest": "14.09.2026 (søkt)",
             "attribusjon": [], "ubelagt": True, "publiseres": False},
        ],
        "ubelagte": [{"navn": "ekspertgruppen",
                      "vist": "Ekspertgruppen for vurdering av lusepåvirkning",
                      "url": "https://trafikklyssystemet.no/Publikasjoner/"
                             "Ekspertgrupperapporter"}],
        "akva_dato": "2026-09-14", "eierskap_dato": "2026-09-14",
        "enhet_dato": "2026-09-14", "lusetall_uker": 764,
        "lus_fra": "2012-01-02", "lus_til": "2026-08-17",
        "lus_dode": nettsted.dode_kolonner(),
        "kontakt": "", "repo": "https://github.com/heinenordboe-cloud/havbruk-radar",
        "forfatter": "Heine Valø Nordbøe", "bygget": "2026-09-20",
    }
    om.update(overstyr)
    return nettsted._miljo().get_template("om.html.j2").render(
        om=om, laan=nettsted.VAART_LAAN,
        **_grunn("om", bygget=om["bygget"],
                 attribusjon=nettsted.attribusjon(nettsted.OM_KILDER)))


def test_om_siden_oppgir_dekning_og_hvem_som_er_utelatt():
    flat = " ".join(_om().split())
    # Tallet formateres nå av `antall()`, med hardt tusenskille.
    # NORSK FORMATERING: tusenskille i begge tallene, komma som
    # desimaltegn, og én desimal. «96.35 %» leses av en norsk leser som
    # nittiseks tusen.
    #
    # Leses av RÅ html og ikke av `flat`: `str.split()` regner hardt
    # mellomrom som mellomrom, så normaliseringen over ville flatet ut
    # nettopp det tegnet prøven handler om.
    raa = _om()
    for bit in ("1\u00a0717 av", "1\u00a0782 lokaliteter",
                "(96,3\u00a0%)"):
        assert bit in raa, bit
    assert "sektor 8200" in flat and "2300" in flat
    assert "personregister" in flat
    # Skjevheten skal stå, ikke bare tallet.
    assert "små, personeide anlegg" in flat


def test_fraskrivelsen_utledes_av_kildenes_attribusjoner():
    """Bunnteksten sa fire navn som fast tekst. Lovdata og
    regjeringen.no manglet på sidene som bruker dem."""
    assert nettsted.fraskrivelse(("akvakultur",)) == ["Fiskeridirektoratet"]
    assert nettsted.fraskrivelse(("lusetall",)) == ["BarentsWatch",
                                                    "Mattilsynet"]
    # Trafikklysvedtaket siterer Lovdata, og PO-siden departementet — når
    # kunngjøringene vises. Fra 04.11.2026 viser områdesiden også
    # innehaverne, lusetallene og lusegrensa (rødt lag F11).
    po = ("akvakultur", "trafikklysvedtak")
    assert nettsted.fraskrivelse(po) == ["Fiskeridirektoratet", "Lovdata"]
    assert nettsted.fraskrivelse(po, i_tillegg=("regjeringen.no",)) == [
        "Fiskeridirektoratet", "Lovdata", "regjeringen.no"]
    assert nettsted.fraskrivelse(nettsted.PO_KILDER) == [
        "Fiskeridirektoratet", "Brønnøysundregistrene", "Lovdata",
        "BarentsWatch", "Mattilsynet"]
    # Deduplisert: to kilder med samme setning gir ett navn.
    assert nettsted.fraskrivelse(("eierskap", "eierskap_historikk")) == [
        "Fiskeridirektoratet", "Brønnøysundregistrene"]


def test_en_attribusjonssetning_uten_ansvarlig_kaster():
    """En fraskrivelse som stilltiende utelater en rettighetshaver er
    verre enn ingen. Kommer en ny setning til, skal bygget si fra."""
    with pytest.raises(nettsted.UbelagtKilde):
        nettsted.fraskrivelse(("falsk",),
                              vilkaar={"falsk": ("Ny setning ingen svarer for",)})


def test_hver_attribusjonssetning_i_registeret_har_en_ansvarlig():
    """Ikke bare de kildene som vises i dag: en kilde som tas i bruk på
    en ny side skal ikke felle bygget med en gang."""
    for navn, setninger in nettsted.kildevilkaar().items():
        for setning in (setninger or ()):
            assert setning in nettsted.ANSVARLIG_FOR, f"{navn}: {setning!r}"


def test_verken_tar_eller_og_ikke_og():
    """«Verken A, B og C» er ikke norsk."""
    assert visningsord.liste(["A", "B", "C"], "eller") == "A, B eller C"
    assert visningsord.liste(["A", "B", "C"]) == "A, B og C"


def test_setningen_om_lokaliteter_uten_omraade_kommer_av_dataene():
    """«Landbaserte anlegg og ferskvannslokaliteter har ingen» dekket
    ikke de 44 slakteriene, de 299 sjølokalitetene for andre arter
    eller de 56 lakselokalitetene i sjø.

    Tallene HENTES av dataene: en setning med et tall i seg er en
    påstand som råtner.
    """
    akva = {
        "1": {"prodomraade_kode": "4"},
        "2": {"prodomraade_kode": "", "plasseringstype": "Onshore"},
        "3": {"prodomraade_kode": "", "plasseringstype": "Offshore",
              "vanntype": "Salt", "er_slakteri": "True", "arter": "SALMON"},
        "4": {"prodomraade_kode": "", "plasseringstype": "Offshore",
              "vanntype": "Salt", "arter": "SHELL_FISH"},
        # Den ene som forklaringen IKKE dekker.
        "5": {"prodomraade_kode": "", "plasseringstype": "Offshore",
              "vanntype": "Salt", "arter": "SALMON"},
    }
    assert nettsted.uten_omraade(akva) == {"uten": 4, "rest": 1, "forklart": 3}
    tekst = nettsted.uten_omraade_tekst(akva)
    assert "3 av de 4 lokalitetene uten område" in tekst
    assert "1 lakselokaliteter i sjø står også uten område" in tekst
    assert "registeret sier ikke hvorfor" in tekst


def test_tegnforklaringen_viser_bare_farger_som_brukes():
    """En forklaring på et tegn som ikke står noe sted, er en forklaring
    leseren leter etter og ikke finner."""
    bare_gul = [{"farge_klasse": "lys-gul",
                 "stripe": [{"klasse": "lys-gul"}]}]
    assert [t["ord"] for t in nettsted._tegnforklaring(bare_gul)] == ["gul"]

    med_hull = [{"farge_klasse": "lys-rod",
                 "stripe": [{"klasse": ""}, {"klasse": "lys-gronn"}]}]
    assert [t["ord"] for t in nettsted._tegnforklaring(med_hull)] == [
        "rød", "grønn", "ikke oppgitt"], "rekkefølgen er alvorsgrad, sist fravær"


def test_brodsmulen_starter_med_forside_overalt():
    """Åtte maler sa «Kystloggen», tre sa «Forside». Første ledd i en
    brødsmulesti er stedet du kom fra, ikke navnet på nettstedet — det
    står i ordmerket rett over."""
    maler = Path(__file__).resolve().parents[1] / "maler"
    for sti in sorted(maler.glob("*.html.j2")):
        t = sti.read_text(encoding="utf-8")
        if '<ol>' in t and 'class="sti"' in t:
            assert '<li><a href="/">Kystloggen</a></li>' not in t, sti.name


def test_menyen_har_sju_punkter_og_om_og_folg_staar_i_bunnteksten():
    """«Om» og «Følg med» flyttet fra menyen til bunnteksten
    27.09.2026, og skal stå ETT sted — ikke to, og ikke null. Kommuner og
    Fasiten kom inn i menyen 23.11.2026 (16b).

    En lenke som står begge steder er to veier til det samme i samme
    synsfelt; en som står ingen steder er en side ingen finner.

    `/om/` MÅ SJEKKES SOM HEL LENKE. Bunnteksten har fra før tre ankre
    inn i den sida — `/om/#innsamling` og to til — og en telling på
    delstrengen `/om/` ville sagt fire der svaret er én.
    """
    meny = (Path(__file__).resolve().parents[1] / "maler"
            / "meny.html.j2").read_text(encoding="utf-8")
    base = (Path(__file__).resolve().parents[1] / "maler"
            / "base.html.j2").read_text(encoding="utf-8")

    assert meny.count("<li>") == 7, "menyen skal ha sju punkter"
    for maal in ('href="/lokalitet/"', 'href="/produksjonsomrade/"',
                 'href="/selskap/"', 'href="/kommune/"', 'href="/endringer/"',
                 'href="/fasiten/"', 'href="/sok/"'):
        assert meny.count(maal) == 1, maal
    for borte in ('href="/om/"', 'href="/#folg"'):
        assert borte not in meny, f"{borte} står fortsatt i menyen"

    # Bunnteksten, nøyaktig én gang hver.
    assert base.count('href="/om/"') == 1, "«Om» mangler eller står to ganger"
    assert base.count('href="/#folg"') == 1, "«Følg med» — samme"


def test_omraader_er_menytekst_og_ikke_et_navnebytte():
    """Bare ORDET i menyen er kortet ned. Lenkemålet, `meny_aktiv` og
    sidetittelen er uendret — et navnebytte ville vært en annen
    beslutning, og den er ikke tatt."""
    meny = (Path(__file__).resolve().parents[1] / "maler"
            / "meny.html.j2").read_text(encoding="utf-8")
    assert ">Områder</a>" in meny
    assert 'href="/produksjonsomrade/"' in meny
    assert 'meny_aktiv == "produksjonsomrade"' in meny
    # Sidetittelen står i nettsted.py og er ikke rørt.
    kode = (Path(__file__).resolve().parents[1]
            / "nettsted.py").read_text(encoding="utf-8")
    assert 'meny_aktiv="produksjonsomrade"' in kode


def test_sokeblokka_er_skjult_for_skjermlesere_og_staar_for_soket(tmp_path):
    """Blokka først i `main` er for Pagefind: metadataene og ordene som
    skal veie tungt. Den er skjult for øyet (`.visuelt-skjult`) og, fra
    16.11.2026, for skjermlesere (`aria-hidden`). Ingenting i den kan få
    fokus, ellers ville `aria-hidden` skjult noe en tastaturbruker står på.
    At Pagefind fortsatt leser den, prøves mot den ekte indeksen i
    tests/test_smalskjerm.py."""
    nettsted.skriv_fasiten(tmp_path)
    side = (tmp_path / "fasiten" / "index.html").read_text("utf-8")
    blokk = re.search(r'<main\b[^>]*>\s*<div class="visuelt-skjult" aria-hidden="true">'
                      r'(.*?)</div>', side, re.S)
    assert blokk, "søkeblokka står ikke først i main med aria-hidden"
    assert '<span data-pagefind-weight="10">fasiten fasit anslag</span>' in blokk.group(1)
    assert 'data-pagefind-meta="sidetype[data-verdi]" data-verdi="Liste"' in blokk.group(1)
    assert not re.search(r"<(?:a|button|input|select|textarea)\b|tabindex", blokk.group(1))
    # Vekten står bare der: en ny vektet tekst et annet sted i grunnmalen
    # ville vært synlig for en skjermleser igjen.
    mal = (Path(nettsted.MALER) / "base.html.j2").read_text("utf-8")
    mal = re.sub(r"\{#.*?#\}", "", mal, flags=re.S)
    assert mal.count("data-pagefind-weight") == 1
    assert mal.index('aria-hidden="true"') < mal.index("data-pagefind-weight")


def test_sok_er_naabar_fra_menyen_og_markerer_seg_selv():
    """`/sok/` var bare nåbar fra søkefeltet i heroen, altså fra
    forsiden. Fra en lokalitetsside fantes det ingen vei dit.

    `meny_aktiv="sok"` ble satt av `skriv_sok()` fra før — det var
    menypunktet som manglet, ikke verdien."""
    meny = (Path(__file__).resolve().parents[1] / "maler"
            / "meny.html.j2").read_text(encoding="utf-8")
    assert 'href="/sok/"' in meny and 'meny_aktiv == "sok"' in meny
    kode = (Path(__file__).resolve().parents[1]
            / "nettsted.py").read_text(encoding="utf-8")
    assert 'meny_aktiv="sok"' in kode


def test_besokte_lenker_har_samme_farge_som_andre():
    """Nesten hver lenke her er NAVIGASJON. En leser som har vært på 40
    av 1 782 lokalitetssider fikk et lilla mønster som ikke betyr noe om
    dataene — fargen bar hennes egen historikk, ikke innholdet."""
    css = (Path(__file__).resolve().parents[1] / "maler" / "stil.css"
           ).read_text(encoding="utf-8")
    assert "a:visited { color: var(--rust); }" in css
    assert "a:visited { color: var(--besokt); }" not in css


def _fargeregler(css: str) -> dict[tuple[str, str], str]:
    """{(kontekst, velger): farge} for hver regel som setter `color`.

    KONTEKSTEN ER MED, og det er ikke pynt: `@media print` setter
    `a { color: #000 }`, og en flat oppslagstabell lot den overskrive
    grunnregelens `a`. Da sammenlignet prøven en skjermregel med en
    papirregel og meldte brudd på noe som ikke var ett.

    Kommentarer fjernes først: en `/* ... */` med `{` i ville ellers
    telt som en blokk.
    """
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    ut: dict[tuple[str, str], str] = {}
    stabel: list[str] = []
    i = 0
    while i < len(css):
        j, k = css.find("{", i), css.find("}", i)
        if j < 0 and k < 0:
            break
        if k >= 0 and (j < 0 or k < j):
            if stabel:
                stabel.pop()
            i = k + 1
            continue
        hode = css[i:j].strip()
        if hode.startswith("@"):
            stabel.append(hode)
            i = j + 1
            continue
        slutt_ = css.find("}", j)
        farge = re.search(r"(?<![-\w])color:\s*([^;}]+)", css[j + 1:slutt_])
        if farge:
            kontekst = " ".join(stabel)
            for velger in hode.split(","):
                ut[(kontekst, velger.strip())] = farge.group(1).strip()
        i = slutt_ + 1
    return ut


# `:visited`-REGLER SOM AVVIKER MED VITENDE OG VILJE.
#
# Tre sto her fra 27.09.2026 — `.mork a`, `.om-innhold a` og
# `.sokeliste > li > a` — som synlige valg ingen hadde tatt stilling til.
# Designrunden 08.10.2026 tok stilling: alle tre har nå samme farge
# besøkt som ubesøkt, og lista er tom. Den står, fordi et nytt unntak
# skal måtte skrives inn her med en grunn.
VISITED_UNNTAK: set[str] = set()


def test_ingen_visited_regel_endrer_farge():
    """Spørsmålet stilles over ALLE `:visited`-regler, ikke bare den ene.

    `test_besokte_lenker_har_samme_farge_som_andre` leser den GLOBALE
    `a:visited` og sier god for stilarket på det grunnlaget. Den var
    grønn 27.09.2026 mens FIRE regler ga en besøkt lenke en annen farge
    enn en ubesøkt. Den ene av dem brukte `--farge-lenke-besokt` og ble
    rettet da; de tre andre sto i `VISITED_UNNTAK` til 08.10.2026.

    Det er formen fra CLAUDE.md 1b-2: en kontroll som måler noe som
    LIGNER det den skal måle — én regel der spørsmålet gjelder sytten.

    HVORFOR STATISK OG IKKE I NETTLESEREN: `:visited` kan ikke leses
    tilbake. `getComputedStyle` returnerer den ubesøkte fargen av
    personvernhensyn, og `element.matches(":visited")` er alltid usann.
    MÅLT 27.09.2026: en kontroll med en knallgrønn `:visited`-regel
    injisert i headless Chromium ga fortsatt rust i pikslene — altså
    kan nettleseren her ikke svare på spørsmålet i det hele tatt.
    Kaskaden er derimot bestemt, og den kan leses.
    """
    css = (Path(__file__).resolve().parents[1] / "maler" / "stil.css"
           ).read_text(encoding="utf-8")
    regler = _fargeregler(css)
    besokte = {n: f for n, f in regler.items() if n[1].endswith(":visited")}
    assert len(besokte) >= 15, f"fant bare {len(besokte)} :visited-regler"

    avvik = []
    for (kontekst, velger), farge in sorted(besokte.items()):
        grunn = velger[: -len(":visited")]
        # Grunnregelen kan stå i samme kontekst eller på toppnivå.
        ventet = regler.get((kontekst, grunn), regler.get(("", grunn)))
        assert ventet is not None, (
            f"`{velger}` har ingen tilsvarende `{grunn}` å sammenligne med")
        if ventet != farge and velger not in VISITED_UNNTAK:
            avvik.append(f"`{velger}` gir {farge}, `{grunn}` gir {ventet}")
    assert not avvik, "besøkte lenker med egen farge:\n  " + "\n  ".join(avvik)

    # UNNTAKENE MÅ FORTSATT AVVIKE. En som er rettet skal ut av lista,
    # ellers vokser lista til et sted der ingen sjekker om den stemmer.
    for velger in VISITED_UNNTAK:
        treff = [(n, f) for n, f in besokte.items() if n[1] == velger]
        assert treff, f"`{velger}` finnes ikke lenger — ta den ut av lista"
        (kontekst, _), farge = treff[0]
        grunn = velger[: -len(":visited")]
        ventet = regler.get((kontekst, grunn), regler.get(("", grunn)))
        assert ventet != farge, (
            f"`{velger}` er rettet — ta den ut av `VISITED_UNNTAK`")


def test_innholdslista_paa_om_ser_ut_som_lenker():
    css = (Path(__file__).resolve().parents[1] / "maler" / "stil.css"
           ).read_text(encoding="utf-8")
    blokk = re.search(r"\.om-innhold a \{([^}]*)\}", css).group(1)
    assert "var(--rust)" in blokk
    assert "text-decoration-line: underline" in blokk


def test_flata_sitter_paa_de_klikkbare_brikkene():
    """En markering rundt alt sier ingenting om hva som fører et sted.
    Brikker med rader har en tonet flate. (Til 08.10.2026 var markeringen
    en ramme; den er byttet mot flate.)

    BRIKKA UTEN FLATE ER BORTE fra R1c (03.12.2026): en type med null har
    ingen brikke, så hver brikke som står der, fører et sted. Regelen
    for den dempede skal ikke bli stående som død stil."""
    css = (Path(__file__).resolve().parents[1] / "maler" / "stil.css"
           ).read_text(encoding="utf-8")
    brikke = re.search(r"\n\.typemerke \{([^}]*)\}", css).group(1)
    assert "background: var(--papir2)" in brikke, brikke
    assert not re.search(r"\.typemerke--tom[^{}]*\{", css)


def test_ukesiden_har_brikker_og_ingen_avkrysningsbokser():
    """To filtre for det samme er ett for mye, og det ene som forsvant
    uten JavaScript var det som så ut som et skjema."""
    mal = (Path(__file__).resolve().parents[1] / "maler"
           / "endringer-uke.html.j2").read_text(encoding="utf-8")
    assert 'class="typemerker"' in mal, "brikkene skal stå"
    assert "checkbox" not in mal
    assert "typefilter" not in mal
    js = (Path(__file__).resolve().parents[1] / "maler" / "kystloggen.js"
          ).read_text(encoding="utf-8")
    assert "endringsfilter" not in js
    assert "data-uten-js" not in js, "markøren har ingenting å skjule lenger"


def test_ingen_bildetekst_inne_i_scrollramma():
    """MÅLT ved 390px: en `<caption>` ligger inne i tabellen og dermed
    inne i ramma med `overflow-x: auto`. En tabell bredere enn skjermen
    dro forbeholdet med seg ut av kanten — og forbeholdet er det
    viktigste på siden.
    """
    for html in (_side(), _om()):
        for ramme in re.findall(
                r'<div class="tabellramme".*?</div>', html, re.S):
            assert "<caption" not in ramme, ramme[:120]
            assert 'class="tabelltittel"' not in ramme, ramme[:120]
        # Og teksten finnes fortsatt, utenfor ramma.
        assert 'class="tabelltittel"' in html


def test_det_klebrige_tabellhodet_er_ugjennomsiktig():
    """`--farge-hode` var ALDRI DEFINERT. `var()` uten reserve faller
    til ingenting, bakgrunnen ble gjennomsiktig, og radene rullet under
    overskriftene. Et navn som ikke finnes feiler ikke i CSS."""
    css = (Path(__file__).resolve().parents[1] / "maler" / "stil.css"
           ).read_text(encoding="utf-8")
    # REGELEN MED `position: sticky`, og ikke den første som heter
    # `thead th` — mørk modus har sin egen.
    blokker = [b for b in re.findall(r"thead th \{([^}]*)\}", css)
               if "position: sticky" in b]
    assert len(blokker) == 1, blokker
    m = re.search(r"background:\s*var\((--[\w-]+)\)", blokker[0])
    assert m, blokker[0]
    token = m.group(1)
    assert f"{token}:" in css, f"{token} er brukt uten å være definert"


def test_fargeruta_i_registertabellen_har_fyll():
    """`data-felt` gir ::before-ruta; `lys-*` gir fyllet. Uten klassen
    sto ruta TOM i begge moduser, ved siden av ordet «gul» — og en tom
    rute ved siden av et fargeord leses som at fargen mangler."""
    html = _side()
    m = re.search(r'<td[^>]*data-felt="prodomraade_status"[^>]*>', html)
    assert m, "fant ingen fargecelle"
    assert "lys-gul" in m.group(0), m.group(0)
    # Stilarket fyller den i BEGGE moduser: fyllet står på klassen, og
    # bare RINGEN byttes i mørk modus.
    css = (Path(__file__).resolve().parents[1] / "maler" / "stil.css"
           ).read_text(encoding="utf-8")
    assert "td.lys-gul::before   { background: var(--lys-gul); }" in css
    assert ".mork td.lys-gul::before" not in css, (
        "fyllet skal ikke overstyres i mørk modus")


def test_forste_oyeblikksbilde_staar_kronologisk():
    """Posten ble lagt til sist, og lista er nyest først — riktig helt
    til en post er ELDRE. Sykdomsflagg dateres til UKA de gjelder for,
    og en slik dato kan ligge før første øyeblikksbilde."""
    endringer = [
        {"dato": "2026-09-21", "datoslag": "henting", "datoord": "Observert",
         "etikett": "Kapasitet", "felt": "kapasitet", "fra": "1", "til": "2",
         "gjelder": "lokaliteten", "kilde": "akvakultur"},
        # ELDRE enn første øyeblikksbilde, fordi kilden daterer til uka.
        {"dato": "2026-07-06", "datoslag": "verden", "datoord": "Gjelder",
         "etikett": "ILA", "felt": "har_ila", "fra": "Nei", "til": "Ja",
         "gjelder": "lokaliteten", "kilde": "lusetall"},
    ]
    poster = nettsted._observert_historikk(
        endringer, [{"kilde": "akvakultur", "fra": "2026-08-17"}], None)

    datoer = [p["dato"] for p in poster]
    assert datoer == sorted(datoer, reverse=True), datoer
    forste = next(p for p in poster if p["forste"])
    assert poster.index(forste) == 1, "mellom 21.09 og 06.07"
    # HVER KILDE MED SIN DATO, og datasettets navn — ikke kilde-id-en.
    assert forste["dekning"] == [{"kilde": "akvakultur",
                                  "navn": "Akvakulturregisteret",
                                  "fra": "2026-08-17"}]


def test_d_ingen_endringer_star_en_gang_med_en_dato():
    """Hull d, MÅLT 20.10.2026: 382 sider sa både «Ingen endringer siden
    første øyeblikksbilde 17. august» og «ingen vesentlige endringer siden
    2. september». Nå står påstanden én gang — i oppsummeringen, med
    datoen der begge kildene er dekket — og tidslinja viser første henting
    per kilde."""
    dekning = [{"kilde": "akvakultur", "fra": "2026-08-17"},
               {"kilde": "eierskap", "fra": "2026-09-02"}]
    html = _side(endringer=[], dekning_fra=dekning,
                 akva_dato="2026-10-19", eierskap_dato="2026-10-19")
    flat = " ".join(re.sub(r"<[^>]+>", " ", html).split())
    assert flat.count("endringer siden") == 1, flat.count("endringer siden")
    assert "Ingen vesentlige endringer siden 2. september 2026" in flat
    assert "Første øyeblikksbilde" not in flat
    # FRA R1c (03.12.2026): datoen vi begynte står i overskriften, og hver
    # kilde med sin dato bak et klikk under lista.
    assert "Akvakulturregisteret: 17.08.2026 Tillatelsene: 02.09.2026" in flat


# Enhetsregisteret BEKREFTER at tildelt-nummeret i fiksturen finnes.
_BEKREFTET = {"928957489": {"bekreftet": True, "kilde": "enhetsregisteret",
                            "gjelder": "2026-09-14", "slettet": None}}


def test_e_navnet_i_dag_staar_paa_samme_linje():
    """Hull e: «(i dag:  Halibut AS)» var et linjeskift i malen, ikke et
    avkortet navn. Kilden og Brønnøysund sier begge «HALIBUT AS»."""
    html = _side(_enhetsstatus=_BEKREFTET)
    assert re.search(r"\(i dag: <span[^>]*>Salmar Nord AS</span>\)", html)
    assert not re.search(r"\(i dag:\s*\n", html)


def test_i_dag_bare_naar_enhetsregisteret_bekrefter_at_enheten_finnes():
    """Rødt lag F4. «(i dag: Landøy Fiskeoppdrett AS)» sto om en enhet
    slettet 18.05.2019. Navnet er Fiskeridirektoratets; uten at
    Enhetsregisteret bekrefter enheten, står det som deres."""
    flat = " ".join(re.sub(r"<[^>]+>", " ", _side()).split())
    assert "i dag:" not in flat
    assert "ifølge Fiskeridirektoratet: Salmar Nord AS" in flat


def test_slettet_i_enhetsregisteret_staar_med_dato_og_herkomst():
    status = {"928957489": {"bekreftet": False,
                            "kilde": "enhetsregisteret_oppslag",
                            "gjelder": "2026-11-04",
                            "slettet": {"dato": "2019-05-18",
                                        "kilde": "enhetsregisteret_oppslag",
                                        "gjelder": "2026-11-04"}}}
    html = _side(_enhetsstatus=status)
    flat = " ".join(re.sub(r"<[^>]+>", " ", html).split())
    assert "i dag:" not in flat
    assert re.search(r"ifølge Fiskeridirektoratet: Salmar Nord AS · slettet "
                     r"i Enhetsregisteret \S", flat), flat
    assert 'datetime="2019-05-18"' in html
    assert 'data-kilde="enhetsregisteret_oppslag"' in html
    # Porten krever at kilden og datoen står i en herkomstlinje.
    assert re.search(r'class="herkomst">Brønnøysund · <time datetime='
                     r'"2026-11-04">', html)


def test_oppslaget_gir_aldri_i_dag():
    """En enhet som fantes den dagen vi spurte, finnes ikke nødvendigvis
    nå. Bare det ukentlige uttrekket kan bekrefte «i dag»."""
    from core import snapshot as snap
    status = nettsted._enhetsstatus("2026-11-02", {
        "928957489": {"navn": "SALMAR ASA"},
        "931967061": {"navn": "X", "slettedato": "2019-05-18"}})
    assert status["928957489"]["bekreftet"] is True
    assert status["931967061"]["bekreftet"] is False
    assert status["931967061"]["slettet"]["dato"] == "2019-05-18"


def test_f_siste_komplette_uke_er_en_etikett_og_ikke_en_forklaring():
    html = " ".join(_side().split())
    assert ('Siste komplette uke: <time datetime="2026-08-17">uke 34, 2026</time>'
            in html)
    assert "hentes fire uker på etterskudd" not in html


def test_ingen_vist_kilde_staar_som_nei():
    """«Vises her» utledes av hva byggene oppgir, ikke skrevet for hånd.

    Prøven leser HVER `kilder=`-tuppel i modulen og krever at hvert navn
    er med i `viste_kilder()`. En ny sidetype som tar med en kilde, kan
    da ikke la den stå som «nei» på /om/ uten at dette faller.

    MÅLT 24.09.2026: kolonnen leste `navn in OM_KILDER` — kildene
    om-siden SELV bruker — og sto derfor «nei» for `biomasselag`, som
    står på hver ukesside.
    """
    import ast

    kilde = (Path(__file__).resolve().parents[1] / "nettsted.py"
             ).read_text(encoding="utf-8")
    tre = ast.parse(kilde)
    navngitte = {n.targets[0].id: [e.value for e in n.value.elts]
                 for n in ast.walk(tre)
                 if isinstance(n, ast.Assign)
                 and isinstance(n.targets[0], ast.Name)
                 and n.targets[0].id.endswith("KILDER")
                 and isinstance(n.value, ast.Tuple)
                 and all(isinstance(e, ast.Constant) for e in n.value.elts)}
    assert navngitte, "fant ingen KILDER-tupler"

    # ANALYSESIDEN bygges ikke fra 10.10.2026, og kildene dens er da
    # ikke vist av den.
    navngitte.pop("ANALYSE_KILDER")
    vist = nettsted.viste_kilder()
    for navn, kilder in sorted(navngitte.items()):
        for k in kilder:
            assert k in vist, f"{navn} tar med {k!r}, som ikke er i viste_kilder()"

    # Og kolonnen skal si «ja» for hver av dem.
    rader = {k["navn"]: k["publiseres"] for k in _om_kilderader()}
    for k in sorted(vist):
        assert rader.get(k) is True, f"{k} vises, men står som «nei»"


def _om_kilderader():
    """Kilderadene om-siden bygger, uten å bygge hele siden."""
    return [{"navn": navn, "publiseres": navn in nettsted.viste_kilder()}
            for navn in sorted(nettsted.LISENSRAD)]


def test_om_siden_sier_i_klartekst_at_lisensen_ikke_er_dokumentert():
    """«UBELAGT» er vårt arbeidsord, ikke et ord en leser kjenner.

    Ordet sto i to setninger og i en tabellcelle. Kilden skal dessuten
    navngis med sitt EGET navn og lenkes til, ikke med mappenavnet i
    data/raw — se `visningsord.KILDENAVN` og `KILDE_URL`.
    """
    html = _om()
    flat = " ".join(html.split())
    assert "UBELAGT" not in flat
    assert "lisensen er ikke dokumentert" in flat
    assert "En kilde vi ikke har funnet lisensvilkåret for" in flat
    assert "Ekspertgruppen for vurdering av lusepåvirkning" in flat
    assert "trafikklyssystemet.no/Publikasjoner/Ekspertgrupperapporter" in flat


def test_om_siden_har_ferdig_formatert_sitering():
    flat = " ".join(_om().split())
    assert "Heine Valø Nordbøe (2026)" in flat
    assert "Kystloggen: sammenstilte registerdata om norsk akvakultur" in flat
    assert "Bygget 20.09.2026" in flat, "ISO bare i datetime (R1a)"
    # ADRESSEN ER NETTSTEDET, ikke koderepoet: den som siterer et tall,
    # siterer siden tallet står på.
    assert "https://kystloggen.no" in flat
    assert "github.com" not in flat.split("Sitering")[1].split("Hva nettstedet")[0]
    # Og den generelle referansen peker videre til den presise.
    assert "«Siter denne siden»" in flat
    # Kildenes egen attribusjon er ikke valgfri, og det skal stå.
    assert "må kildenes egen attribusjon følge med" in flat


def test_om_siden_uten_kontaktadresse_peker_til_github():
    uten = " ".join(_om(kontakt="").split())
    assert "Kontakt går via GitHub" in uten
    assert "mailto:" not in uten

    med = _om(kontakt="noen@eksempel.no")
    assert 'mailto:noen@eksempel.no' in med


@pytest.mark.parametrize("miljo", [None, "", "noen-andre@eksempel.no"])
def test_kontaktadressen_er_den_samme_med_og_uten_variabelen(monkeypatch,
                                                              miljo):
    """Adressen på siden står i config.yml. `HAVBRUK_KONTAKT` er
    User-Agent og ingenting annet — fram til 07.10.2026 ga det samme
    bygget ulike sider på Heines maskin og i Actions."""
    if miljo is None:
        monkeypatch.delenv("HAVBRUK_KONTAKT", raising=False)
    else:
        monkeypatch.setenv("HAVBRUK_KONTAKT", miljo)
    assert nettsted._kontakt() == "kontakt@kystloggen.no"
    side = _om(kontakt=nettsted._kontakt())
    assert "mailto:kontakt@kystloggen.no" in side
    assert "noen-andre" not in side


def test_om_siden_sier_hva_som_bevisst_ikke_hentes():
    flat = " ".join(_om().split())
    assert "Ingen roller" in flat
    assert "konsernstruktur" in flat


# ---- maskinfilene -----------------------------------------------------
#
# sitemap.xml, robots.txt, llms.txt. Domenet er ikke avgjort, og ingen av
# dem finner på ett — se docs/beslutninger/2026-09-16-url-struktur.md.

@pytest.fixture
def smaafelles():
    from types import SimpleNamespace
    return SimpleNamespace(
        akva={"10001": {"navn": "A", "tillatelser": "N-T-0001",
                        "breddegrad": "60.0", "lengdegrad": "5.0"}},
        po_navn={"8": "Helgeland til Bodø"},
        lokaliteter_per_po={"8": ["10001"]},
        tillatelser_per_eier={"912345678": ["N-T-0001"],
                              "954744469": ["H-FJ-0018"]},
        eierskap={"N-T-0001": {"eier_type": "LimitedLiabilityCompany",
                               "eier_navn": "TESTLAKS AS",
                               "lokaliteter": "10001"},
                  "H-FJ-0018": {"eier_type": "JointlyOwnedShippingCompany",
                                "lokaliteter": "11593"}},
        tillatelser_per_lokalitet={"10001": {"N-T-0001"}},
        enhet={}, enhet_dato="2026-09-14", eierskap_dato="2026-09-14",
        akva_dato="2026-09-14", lusetall_snapshots=["2012-01-02", "2026-08-17"],
        vilkaar=nettsted.kildevilkaar(), unntak={})


def test_sitemap_bruker_nettstedets_eget_domene(tmp_path, smaafelles,
                                                monkeypatch):
    """Domenet er avgjort 21.09.2026. En usatt variabel betyr nå
    «bygg for kystloggen.no», ikke «vi vet ikke hvor dette skal
    ligge»."""
    monkeypatch.delenv("HAVBRUK_BASEURL", raising=False)
    tekst = nettsted.skriv_sitemap(tmp_path, smaafelles).read_text("utf-8")

    assert "<loc>https://kystloggen.no/lokalitet/10001/</loc>" in tekst
    assert "RELATIVE" not in tekst


def test_tom_baseurl_er_noe_annet_enn_usatt(tmp_path, smaafelles,
                                            monkeypatch):
    """Skillet er med vilje. «Jeg vet ikke hvor denne kopien skal
    ligge» er en tilstand som fortsatt finnes — en forhåndsvisning
    skal ikke fortelle en crawler at den er originalen."""
    monkeypatch.setenv("HAVBRUK_BASEURL", "")
    tekst = nettsted.skriv_sitemap(tmp_path, smaafelles).read_text("utf-8")

    assert "<loc>/lokalitet/10001/</loc>" in tekst
    assert "RELATIVE" in tekst
    assert "kystloggen.no" not in tekst


def test_sitemap_med_domene_er_absolutt(tmp_path, smaafelles, monkeypatch):
    monkeypatch.setenv("HAVBRUK_BASEURL", "https://eksempel.no/")
    tekst = nettsted.skriv_sitemap(tmp_path, smaafelles).read_text("utf-8")

    assert "<loc>https://eksempel.no/lokalitet/10001/</loc>" in tekst
    assert "HAVBRUK_BASEURL er ikke satt" not in tekst


def test_sitemap_utelater_personeier(tmp_path, smaafelles, monkeypatch):
    """Et URL-rom er en liste over hvem som finnes. Eieren kilden kaller
    person skal ikke stå i den heller."""
    monkeypatch.setenv("HAVBRUK_BASEURL", "")
    tekst = nettsted.skriv_sitemap(tmp_path, smaafelles).read_text("utf-8")

    assert "/selskap/912345678/" in tekst
    assert "954744469" not in tekst


def test_llms_peker_paa_indeksene_ikke_paa_hver_side(tmp_path, smaafelles,
                                                     monkeypatch):
    """En fil med 1782 lenker ville vært den samme lista som
    sitemap.xml, bare dårligere."""
    monkeypatch.setenv("HAVBRUK_BASEURL", "")
    tekst = nettsted.skriv_llms(tmp_path, smaafelles).read_text("utf-8")

    for indeks in ("/lokalitet/", "/produksjonsomrade/", "/selskap/", "/om/"):
        assert f"]({indeks})" in tekst
    assert "/lokalitet/10001/" not in tekst
    assert tekst.startswith("# Kystloggen")
    assert "\n> " in tekst          # sammendraget som blockquote
    assert "Heine Valø Nordbøe" in tekst


def test_robots_aapner_alt_og_peker_paa_sitemapet(tmp_path, monkeypatch):
    monkeypatch.delenv("HAVBRUK_BASEURL", raising=False)
    tekst = nettsted.skriv_robots(tmp_path).read_text("utf-8")
    assert "Allow: /" in tekst
    assert "Disallow" not in tekst
    assert "Sitemap: https://kystloggen.no/sitemap.xml" in tekst

    # Tom streng: kopien vet ikke hvor den ligger, og sier det.
    monkeypatch.setenv("HAVBRUK_BASEURL", "")
    tekst = nettsted.skriv_robots(tmp_path).read_text("utf-8")
    assert tekst.count("Sitemap:") == 1      # den er kommentert ut
    assert "# Sitemap:" in tekst

    monkeypatch.setenv("HAVBRUK_BASEURL", "https://eksempel.no")
    tekst = nettsted.skriv_robots(tmp_path).read_text("utf-8")
    assert "Sitemap: https://eksempel.no/sitemap.xml" in tekst


# ---- fontene ----------------------------------------------------------
#
# Stilarket viser til tre woff2-filer. Kommer en av dem ikke ut, er
# `@font-face` en død lenke og skriften faller til en reserve — en feil
# som ikke gir noen feilmelding og som ingen ser før de ser på siden.
# Prøvene under er de tre måtene den kan oppstå på.

def test_fontene_og_lisensene_kopieres_ut(tmp_path):
    skrevet = nettsted.skriv_fonter(tmp_path)
    navn = {s.name for s in skrevet}
    fonter = nettsted.fontnavn()
    assert navn == {fonter["newsreader.woff2"], "newsreader-OFL.txt",
                    fonter["ibmplexsans.woff2"], fonter["ibmplexmono.woff2"],
                    "ibmplex-OFL.txt"}
    for font in fonter.values():
        assert (tmp_path / font).stat().st_size > 10_000, font
    # OFL 1.1 krever at lisensteksten følger fonten. Den skal være
    # lisensen, ikke en lenke til den. Begge Plex-familiene ligger under
    # den samme fila — se docs/design/IBM-PLEX.md.
    for lisensfil in ("newsreader-OFL.txt", "ibmplex-OFL.txt"):
        lisens = (tmp_path / lisensfil).read_text("utf-8")
        assert "SIL OPEN FONT LICENSE Version 1.1" in lisens, lisensfil


def test_manglende_font_stopper_byggingen(tmp_path, monkeypatch):
    """Stille fallback er verre enn et kast. En side som rendrer i
    reservefonten ser ut som et designvalg."""
    monkeypatch.setattr(nettsted, "MALER", tmp_path / "tom")
    with pytest.raises(FileNotFoundError):
        nettsted.skriv_fonter(tmp_path / "ut")


def test_stilarket_viser_til_en_fil_som_faktisk_sendes_ut():
    """Driftvakten. Byttes fonten i `@font-face` uten at `FONTFILER`
    følger med, peker CSS-en på noe som ikke finnes i rota."""
    vist_til = set(re.findall(r'url\("([^"]+\.woff2)"\)', nettsted.stilark()))
    assert vist_til, "@font-face uten url(...woff2) — er fonten fjernet?"
    # Stilarket viser til navnene MED innholdshash (12.10.2026), og det
    # er de skriv_fonter() legger ut.
    assert vist_til == set(nettsted.fontnavn().values())
    # Og andre veien: en font som SENDES UT uten at noe viser til den,
    # er 35 kB hver leser laster ned for ingenting.
    assert len(vist_til) == sum(1 for f in nettsted.FONTFILER if f.endswith(".woff2"))


# ---- innholdshash i navnet (12.10.2026) -------------------------------
#
# Herobildet ble byttet 27.09.2026 under de samme navnene, med
# `immutable` og ett års levetid. Safari viste det gamle bildet to uker
# etter. Prøvene under feiler på den gamle oppførselen.

def test_hver_fil_med_immutable_har_innholdshash_i_navnet(tmp_path):
    """Maskinfilene slik bygget skriver dem, og Pagefinds fire slag.
    Med faste navn (før 12.10.2026) gir porten seks funn for fonter og
    bilder og tre for Pagefinds faste filer."""
    import publiseringsvakt
    nettsted.skriv_fonter(tmp_path)
    nettsted.skriv_bilder(tmp_path)
    nettsted.skriv_vertsfiler(tmp_path)
    pf = tmp_path / "pagefind"
    for sti in ("pagefind.js", "pagefind-entry.json", "wasm.nb.pagefind",
                "pagefind.nb_fb97818763.pf_meta", "fragment/nb_01e414c.pf_fragment",
                "index/nb_03d65db.pf_index", "filter/nb_707ddc7.pf_filter"):
        (pf / sti).parent.mkdir(parents=True, exist_ok=True)
        (pf / sti).write_bytes(b"x")
    assert publiseringsvakt.immutablefunn(tmp_path) == []
    # Og prøven ser faktisk filene: alle seks maskinfilene har en regel.
    hashet = [p for p in tmp_path.rglob("*")
              if p.suffix in (".woff2", ".jpg")]
    assert len(hashet) == 6


def test_fast_navn_under_immutable_er_et_funn(tmp_path):
    """Den gamle oppførselen: `bilde/hero-800.jpg` under `/bilde/*`."""
    import publiseringsvakt
    (tmp_path / "bilde").mkdir()
    (tmp_path / "bilde" / "hero-800.jpg").write_bytes(b"gammelt skyfoto")
    # Et navn som ser hashet ut, men er en annen fils sum, faller også.
    (tmp_path / "bilde" / "hero-1600.0123456789.jpg").write_bytes(b"nytt")
    (tmp_path / "_headers").write_text(
        "/bilde/*\n  Cache-Control: public, max-age=31536000, immutable\n",
        encoding="utf-8")
    funn = publiseringsvakt.immutablefunn(tmp_path)
    assert sorted(f.fil for f in funn) == ["bilde/hero-1600.0123456789.jpg",
                                           "bilde/hero-800.jpg"]
    assert all(f.slag == "immutable_uten_hash" and not f.noekkel for f in funn)


def test_pagefinds_faste_filer_har_ingen_immutable_regel(tmp_path):
    """pagefind.js og wasm endres ved versjonsbytte, og entry hentes med
    ?ts=. Ingen av dem skal ha `immutable`."""
    import publiseringsvakt
    nettsted.skriv_vertsfiler(tmp_path)
    pf = tmp_path / "pagefind"
    pf.mkdir()
    for navn in ("pagefind.js", "pagefind-entry.json", "wasm.nb.pagefind"):
        (pf / navn).write_bytes(b"x")
    (tmp_path / "_headers").write_text(
        (tmp_path / "_headers").read_text(encoding="utf-8")
        + "\n/pagefind/*\n  Cache-Control: public, max-age=31536000, immutable\n",
        encoding="utf-8")
    assert len(publiseringsvakt.immutablefunn(tmp_path)) == 3, \
        "den gamle regelen `/pagefind/*` skal felle de tre"


# ---- gradnettet -------------------------------------------------------
#
# Kartet har ingen kystlinje (ingen lisens), og gradnettet er derfor den
# eneste referansen en leser har. Er det feil plassert, er det verre enn
# ingen referanse: da peker det på noe.

def test_gradnettet_ligger_der_punktene_ligger():
    """Invarianten som bærer hele nettet: en lokalitet på nøyaktig 65
    grader nord skal ha samme y som 65-gradslinja, regnet ut av samme
    projeksjon. Faller de fra hverandre, viser nettet feil sted."""
    akva = {
        "1": {"breddegrad": "58.0", "lengdegrad": "5.0"},
        "2": {"breddegrad": "71.0", "lengdegrad": "31.0"},
        "3": {"breddegrad": "65.0", "lengdegrad": "10.0"},
    }
    punkter, _uten, _hoyde, gitter = nettsted.kartpunkter(akva)
    px = {p["loknr"]: p for p in punkter}
    lat65 = next(l for l in gitter["bredde"] if l["grad"] == 65)
    lon10 = next(l for l in gitter["lengde"] if l["grad"] == 10)
    assert px["3"]["y"] == pytest.approx(lat65["y"], abs=0.1)
    assert px["3"]["x"] == pytest.approx(lon10["x"], abs=0.1)


def test_gradnettet_gaar_ikke_utenfor_utstrekningen():
    """En linje utenfor dataene sier at nettet dekker noe kartet ikke
    gjør. Utstrekningen her er 58,0-71,0 nord: 55 og 75 skal ikke med."""
    akva = {
        "1": {"breddegrad": "58.0", "lengdegrad": "5.0"},
        "2": {"breddegrad": "71.0", "lengdegrad": "31.0"},
    }
    _p, _u, _h, gitter = nettsted.kartpunkter(akva)
    assert [l["grad"] for l in gitter["bredde"]] == [60, 65, 70]
    assert [l["grad"] for l in gitter["lengde"]] == [5, 10, 15, 20, 25, 30]


def test_kart_uten_punkter_gir_tomt_gradnett():
    """Ingen koordinater, ingen utstrekning, ingen linjer. Et nett uten
    kart ville vært et koordinatsystem uten noe i seg."""
    _p, uten, hoyde, gitter = nettsted.kartpunkter(
        {"1": {"breddegrad": "", "lengdegrad": ""}})
    assert uten == ["1"] and hoyde == 0.0
    assert gitter["bredde"] == [] and gitter["lengde"] == []


def test_etikettene_klippes_ikke_av_viewboxen():
    """Den siste lengdegraden ligger få piksler fra kanten. Står
    etiketten til høyre for linja si, er den utenfor bildet."""
    akva = {
        "1": {"breddegrad": "58.0", "lengdegrad": "5.0"},
        "2": {"breddegrad": "71.0", "lengdegrad": "31.0"},
    }
    _p, _u, _h, gitter = nettsted.kartpunkter(akva)
    sist = gitter["lengde"][-1]
    assert sist["etikett_anker"] == "end"
    assert sist["etikett_x"] < sist["x"]
    assert all(l["etikett_anker"] == "start" for l in gitter["lengde"][:-1])
    # Breddegradene står til HØYRE, der kartet er tomt. Ved venstre kant
    # ligger kysten, og «60°N» havnet midt i klyngen i Rogaland.
    assert all(l["etikett_x"] > nettsted.KART_BREDDE / 2
               for l in gitter["bredde"])


def test_lagdelingen_i_kartet_er_rekkefolgen_i_markupen():
    """SVG har ingen z-indeks. Rekkefølgen ER lagdelingen: gradnettet
    under områdene, kystlinja over dem — en kystlinje tegnet først ville
    ligget under tretten fylte flater og ikke vært synlig i det hele
    tatt."""
    html = _forside()
    assert (html.index('class="kart-gitter"')
            < html.index('class="kart-omraader"')
            < html.index('class="kart-land"'))


# ---- lusegrafen -------------------------------------------------------
#
# Grafen legger ikke til én verdi; den er `lus_serie` tegnet. Prøvene
# her handler derfor ikke om utseende, men om at tegningen sier det
# samme som lista — og særlig om det ene den ikke får lov å si.

def _uker(*verdier, brakk=(), fra="2020-01-06", grense=()):
    """Én uke per verdi, mandag for mandag. `None` = kilden oppgir
    ingenting.

    UKER, ikke dager. Fram til 08.10.2026 lagde denne `2020-01-01`,
    `2020-01-02` …, og så lenge grafen plasserte søylene etter
    radnummer, betydde datoen ingenting. Nå er den plassen."""
    start = dt.date.fromisoformat(fra)
    ut = []
    for i, v in enumerate(verdier):
        d = start + dt.timedelta(weeks=i)
        aar, uke, _ = d.isocalendar()
        ut.append({"voksne_hunnlus": "" if v is None else str(v),
                   "brakklagt": "True" if i in brakk else "False",
                   "iso_aar": str(aar), "iso_uke": f"{uke:02d}",
                   "dato": d.isoformat(),
                   "lusegrense": (grense[i] or "") if i < len(grense) else "",
                   # Innenfor BarentsWatchs telling, som `_uke_raa`: kilden
                   # sender flaggene hver uke (MÅLT 26.11.2026).
                   "har_laksefisk": "True", "er_landbasert": "False",
                   "er_slaktemerd": "False"})
    return ut


def test_hullet_faar_ingen_soyle():
    """Den ene feilen grafen ikke får gjøre. Et hull er ikke null, og
    hele tabellen under sier at «–» betyr at kilden ikke oppgir noe
    tall.

    MED SØYLER FALLER PROBLEMET BORT AV SEG SELV. Fram til 22.09.2026
    var dette en kurve, og den måtte BRYTES ved hvert hull for å slippe
    å påstå noe om uka imellom. En uke uten tall har ingen søyle, og et
    tomrom ligner ikke på en null."""
    g = nettsted.lusegraf(_uker(0.4, 0.5, None, 0.6, 0.7))
    assert len(g["soyler"]) == 4, "bare uker med tall får søyle"
    assert g["uten_tall"] == 1 and g["uker_med_tall"] == 4


def test_en_enslig_uke_mellom_to_hull_forsvinner_ikke():
    """En kurve trengte en egen sirkel for en uke mellom to hull, fordi
    en `<polyline>` med ett punkt tegner ingenting. En søyle trenger
    ingen slik reserve — den står der."""
    g = nettsted.lusegraf(_uker(None, 0.9, None))
    assert len(g["soyler"]) == 1
    assert g["soyler"][0]["verdi"] == "0,9"


def test_en_maalt_null_er_en_soyle_og_ikke_ingenting():
    """`y(0)` er nullinja, og en `<rect>` med høyde 0 tegner ikke en
    piksel. Uten et gulv ville «telt til null lus» og «ingen telling»
    sett nøyaktig like ut — som er den samme feilen som over, bare
    andre veien.

    MÅLT på OTERNESET: 124 av 558 uker med tall har verdien 0."""
    g = nettsted.lusegraf(_uker(0.0, 0.5, None))
    assert len(g["soyler"]) == 2
    null = g["soyler"][0]
    assert null["h"] > 0, "en målt null må tegne noe"
    assert null["h"] < 2, "og den må ikke ligne på en verdi"
    assert g["nuller"] == 1


def test_grafen_finnes_ikke_naar_det_ikke_er_noe_aa_tegne():
    """En akse uten en eneste verdi er en ramme som later som om den
    har et innhold."""
    assert nettsted.lusegraf([]) is None
    assert nettsted.lusegraf(_uker(None, None)) is None


def test_uten_kildens_grense_tegnes_ingen_strek():
    """En strek på 0,5 tegnet av oss ville vært en påstand om
    regelverket, ikke en gjengivelse av en kilde. Oppgir ikke
    BarentsWatch en grense, er det ingen linje — ikke en standardverdi."""
    g = nettsted.lusegraf(_uker(0.1, 0.9))
    assert g["grense"] is None
    # Og ingen søyle bærer en egen farge: uten grense er ingen over den.
    assert not any(s["over"] for s in g["soyler"]) and g["over"] == 0
    html = _side(lusegraf=g)
    assert "ikke samlet inn" not in html
    assert "<dt>Tiltaksgrense</dt><dd>ikke oppgitt</dd>" in html
    assert 'class="grense"' not in html


def test_grenselinja_er_kildens_verdi_uke_for_uke():
    """Trapper: vannrett for hver uke, loddrett der grensa skifter.
    0,5 → 0,2 er vårukene fra 2017."""
    g = nettsted.lusegraf(_uker(0.1, 0.1, 0.3, 0.3,
                                grense=("0.5", "0.5", "0.2", "0.2")))
    d = g["grense"]["d"]
    assert d.count("M") == 1 and d.count("V") == 1, d
    assert d.count("H") == 2, "bare knekkpunktene, ikke én bit per uke"
    # Skiftet står ved ukeskiftet mellom uke 2 og 3, og linja slutter
    # ved slutten av uke 4.
    s3 = next(s for s in g["soyler"] if s["uke"].startswith("uke 4,"))
    assert f"H{s3['x']} V" in d
    assert g["grense"]["verdier"] == "0,5 og 0,2"
    assert g["grense"]["uten"] == 0


def test_grenselinja_brytes_der_kilden_ikke_oppgir_grense():
    g = nettsted.lusegraf(_uker(0.1, 0.1, 0.1, grense=("0.5", None, "0.5")))
    assert g["grense"]["d"].count("M") == 2
    assert g["grense"]["uten"] == 1


def test_aksen_tar_med_grensa():
    """Med lave tall ville linja ellers ligget over plottet."""
    g = nettsted.lusegraf(_uker(0.05, 0.1, grense=("0.5", "0.5")))
    assert g["tak"] >= 0.5


def test_soylene_over_grensa_er_rust():
    """Bestilt 09.10.2026, som i overleveringen. «Over» er
    `_over_grensen()`: på grensa er over, og 0,495 rundes til 0,5."""
    g = nettsted.lusegraf(_uker(0.1, 0.5, 0.495, 0.6, 0.3, None,
                                grense=("0.5", "0.5", "0.5", None, "0.2", "0.5")))
    assert [s["over"] for s in g["soyler"]] == [False, True, True, False, True]
    assert g["over"] == 3
    html = _side(lusegraf=g)
    assert html.count('class="over"') == 3
    assert "tegn-over" in html and "3 uker på eller over grensa står i rust" in html


def test_biomassegrafen_har_ingen_tiltaksgrense():
    """REGRESJON 09.10.2026: rustfargen kom ved et tekstbytte også inn i
    `biomassegraf()`, som ikke har noen grense — og alle tretten
    områdesidene feilet med KeyError i porten, ikke i suiten. Det fantes
    ingen prøve for biomassegrafen."""
    g = nettsted.biomassegraf([{"maaned": "2026-07", "tonn": "1200"},
                               {"maaned": "2026-08", "tonn": ""},
                               {"maaned": "2026-09", "tonn": "1500"}])
    assert len(g["soyler"]) == 2
    assert "over" not in g and not any("over" in s for s in g["soyler"])


def test_uten_soyler_over_grensa_ingen_rust_i_tegnforklaringen():
    g = nettsted.lusegraf(_uker(0.1, 0.2, grense=("0.5", "0.5")))
    html = _side(lusegraf=g)
    assert 'class="over"' not in html and "tegn-over" not in html


def test_grenselinja_staar_paa_siden_med_tegnforklaring():
    g = nettsted.lusegraf(_uker(0.1, 0.6, grense=("0.5", "0.5")))
    html = _side(lusegraf=g)
    assert f'<path d="{g["grense"]["d"]}"/>' in html
    assert '<span class="tegn-strek"></span>tiltaksgrense</span>' in html
    assert "<dt>Tiltaksgrense</dt><dd>0,5" in " ".join(html.split())
    assert "ikke oppgitt</dd>" not in html
    # AT STREKEN ER KILDENS, står én gang, på metodesiden.
    assert "tiltaksgrensa BarentsWatch oppgir uke for uke" in \
        " ".join(_om().split())


def test_brakklagte_uker_telles_men_tegnes_ikke_i_grafen():
    """Brakkleggingen sto som en grå stripe under aksen til 26.11.2026.
    Syklusstripa viser den nå (16c, tillegg 2), og grafen har ingen strek:
    den samme opplysningen to ganger i én figur er én for mye. Tallene
    står: hvor mange uker uten tall brakkleggingen forklarer."""
    g = nettsted.lusegraf(_uker(0.1, None, None, 0.2, None, brakk=(1, 2)))
    assert "baand" not in g and "brakk_y" not in g
    assert g["brakklagt"] == 2
    # 3 hull, 2 forklart av brakklegging, 1 uforklart. Regnestykket står
    # i bildeteksten, framfor at båndene ser ut som om de dekker alt.
    assert (g["uten_tall"], g["hull_forklart"], g["hull_uforklart"]) == (3, 2, 1)


def test_kurven_holder_seg_innenfor_plottet():
    """Taket rundes opp til et pent trinn, aldri ned: en verdi over
    taket ville blitt tegnet utenfor ramma."""
    g = nettsted.lusegraf(_uker(0.0, 1.54, 0.3))
    assert g["tak"] >= 1.54
    for s in g["soyler"]:
        assert s["y"] >= g["plott_y"] - 0.05, s
        assert s["y"] + s["h"] <= g["bunn"] + 0.05, s


def test_y_aksen_bruker_pene_trinn():
    """0,4 leses som fire tideler. 0,37 leses ikke som noe."""
    # 0,13 -> 0,15 og ikke 0,20: trinnet er 0,05, og linjene blir
    # 0 / 0,05 / 0,10 / 0,15. Taket er nærmeste trinn OVER verdien, ikke
    # nærmeste runde tall.
    for maks, ventet_tak in ((0.13, 0.15), (1.54, 2.0), (0.04, 0.05), (9.0, 10.0)):
        g = nettsted.lusegraf(_uker(0.0, maks))
        assert g["tak"] == pytest.approx(ventet_tak), maks
        assert g["linjer"][0]["etikett"] == "0"


def test_grafen_og_tabellen_teller_de_samme_ukene():
    """To tall om samme uker, sagt hver for seg, er formen F6 og F7
    hadde. Grafen regnes av `lus_serie` — den samme lista tabellen og
    CSV-en bygges av — og da KAN de ikke bli uenige."""
    serie = _uker(0.1, None, 0.3, None, None, brakk=(3,))
    g = nettsted.lusegraf(serie)
    assert g["uker"] == len(serie)
    assert g["uten_tall"] == sum(1 for u in serie if u["voksne_hunnlus"] == "")


def test_grafen_rendres_med_aksen_under_soylene():
    """SVG har ingen z-indeks. Rekkefølgen i markupen ER lagdelingen:
    aksen under søylene, og grenselinja over dem.

    Brakkleggingen tegnes ikke i grafen fra 26.11.2026 (16c, tillegg 2):
    verken stripa under aksen eller ordet i tegnforklaringen."""
    serie = _uker(0.1, 0.2, None, 0.3, 0.4, brakk=(2,))
    html = _side(lus_serie=serie, lusegraf=nettsted.lusegraf(serie))
    assert html.index('class="akse"') < html.index('class="soyler"')
    assert 'class="brakk"' not in html and "tegn-brakk" not in html
    # Fire uker med tall gir fire søyler; hullet gir ingen.
    assert html.count("<rect") == 4


def test_siden_uten_lusetall_beholder_TABELLEN():
    """Grafen er en TEGNING av tabellen, ikke en forutsetning for den.
    Første utkast la tabellen inne i `{% if lok.lusegraf %}`, og en
    lokalitet uten tegnbar graf mistet tallene også."""
    html = _side(lus_serie=[], lusegraf=None)
    assert 'id="lusetall-uke"' in html
    assert "0.0045454544" in html


def test_siden_uten_lusetall_far_ingen_graf():
    html = _side(lus_serie=[], lus=[], lus_uker=0, lus_fra="", lus_til="",
                 lus_med_tall=0, lusegraf=None, lusetall_snapshots=764)
    assert "<svg class=\"lusegraf\"" not in html
    assert "Ingen lusetall rapportert" in html
    # Ankeret står, på linja med nedlastingene. Tabellen gjør det ikke.
    assert html.count('id="lusetall-uke"') == 1
    assert '<table id="lusetall-uke"' not in html


def test_uten_ett_eneste_lusetall_vises_ikke_tabellen():
    """16c, tillegg 8. Dirdal (10131) står hos BarentsWatch i alle ukene
    uten ett tall: tabellen var 52 rader med «–» og flagg om et anlegg
    kilden ikke teller lus på. Den vises ikke, kildens verdier står i
    nedlastingene, og ankeret `#lusetall-uke` står på linja som lenker dit."""
    uten = [dict(_uke_raa(), voksne_hunnlus="", lus_er_rapportert="False",
                 er_landbasert="True", brakklagt="True")]
    html = _side(lus_serie=uten, lus=nettsted.til_visning(uten), lus_uker=774,
                 lus_med_tall=0, lus_uten_tall=774, lusegraf=None,
                 lusetall_snapshots=774)
    assert "<table id=\"lusetall-uke\"" not in html
    assert "Tabell, siste" not in html
    linje = re.search(r'<p class="etikettlinje" id="lusetall-uke">(.*?)</p>', html, re.S)
    assert linje and "Kildens verdier for alle ukene" in linje.group(1)
    assert _XLSX in linje.group(1) and _ZIP in linje.group(1)
    # Brakkflagget for anlegget på land står ikke i noen tabellcelle.
    assert 'data-felt="brakklagt"' not in html


def test_med_ett_lusetall_staar_tabellen_og_ankeret_er_tabellens():
    html = _side()
    assert html.count('id="lusetall-uke"') == 1
    assert '<table id="lusetall-uke"' in html
    assert "Tabell, siste 1 uke" in " ".join(html.split())


@pytest.mark.parametrize("arter, plassering, ventet", [
    # Moltustranda (12325): laks, på land. Fikk «ikke har laksefisk».
    ("SALMON", "Onshore", "<dt>Akvakulturregisteret</dt><dd>ligger på land</dd>"),
    ("OTHER_FISH; SHELL_FISH", "Offshore",
     "<dt>Akvakulturregisteret</dt><dd>ikke oppført med laks</dd>"),
    ("OTHER_FISH; SALMON", "Onshore", "<dt>Akvakulturregisteret</dt><dd>ligger på land</dd>"),
    # Laks i sjø: registeret forklarer ikke fraværet, og siden gjør det
    # heller ikke.
    ("SALMON", "Offshore", None),
    ("SALMON", "Ocean", None),
])
def test_uten_lusetall_sier_siden_bare_det_registeret_oppgir(
        arter, plassering, ventet):
    """«Det er ventet for anlegg som ikke har laksefisk» sto på HVER side
    uten lusetall, også på 12325, som er oppført med laks."""
    grunn = nettsted._lus_fravaer({"arter": arter,
                                   "plasseringstype": plassering})
    html = _side(lus_serie=[], lus=[], lus_uker=0, lus_fra="", lus_til="",
                 lusegraf=None, lusetall_snapshots=764, lus_fravaer=grunn)
    flat = " ".join(html.split())

    assert "laksefisk" not in flat
    assert "Ingen lusetall rapportert" in flat
    if ventet is None:
        assert "ligger på land" not in flat
        assert "ikke oppført med laks" not in flat
    else:
        assert ventet in flat


def test_uten_tall_men_hos_barentswatch_sier_ikke_at_den_mangler():
    """`lusegraf` er `None` også når lokaliteten STÅR hos BarentsWatch,
    bare uten tall. Moltustranda (12325) står i alle 767 ukene, og siden
    sa «finnes ikke i noen av de 767 ukene» og «null rader» om en
    CSV med 767. MÅLT 06.10.2026: 778 av 783 sider uten lusetall."""
    serie = [_uke_raa(voksne_hunnlus="", lus_er_rapportert="False",
                      brakklagt="True") for _ in range(3)]
    html = _side(lus_serie=serie, lus=nettsted.til_visning(serie),
                 lus_uker=3, lus_uten_tall=3, lus_med_tall=0, lusegraf=None,
                 lusetall_snapshots=767, lus_fravaer="paa_land")
    flat = " ".join(html.split())

    assert nettsted.lusegraf(serie) is None, "forutsetningen for prøven"
    assert "<dt>Hos BarentsWatch</dt><dd>3 av 767 uker, uten tall</dd>" in flat
    assert "ikke i noen av" not in flat
    assert "null rader" not in flat
    assert "<dd>ligger på land</dd>" in flat


def test_nedlastingsknappene_vises_bare_naar_lokaliteten_har_hatt_et_lusetall():
    """12325 står i alle ukene uten ett tall. Nedlastingene i
    verktøylinja vises ikke der; filene og lenkene i teksten under grafen
    blir stående. (Verktøylinja var en rad med omrissknapper fram til
    08.10.2026 — det er de samme lenkene.)"""
    tom = [_uke_raa(voksne_hunnlus="", lus_er_rapportert="False",
                    brakklagt="True") for _ in range(3)]
    html = _side(lus_serie=tom, lus=nettsted.til_visning(tom),
                 lus_uker=3, lus_uten_tall=3, lus_med_tall=0, lusegraf=None,
                 lusetall_snapshots=767, lus_fravaer="paa_land")
    assert 'class="handling handling--last" href="kystloggen-lusetall' not in html
    assert f'href="{_XLSX}"' in html, "lenka i teksten står"
    assert f'href="{_ZIP}"' in html, "lenka i teksten står"

    med = " ".join(_side(lus_med_tall=1).split())
    assert (f'<a class="handling handling--last" href="{_XLSX}" download '
            'aria-label="Lusetall som Excel (.xlsx)">Excel (.xlsx)</a>') in med
    assert (f'<a class="handling handling--last" href="{_ZIP}" download '
            'aria-label="Lusetall som Data (.zip)">Data (.zip)</a>') in med


def test_omraadesiden_sier_ikke_at_den_mangler_begrunnelsen_den_siterer():
    """«Siden viser vedtaket, ikke begrunnelsen» sto på sider som siterte
    departementets begrunnelse ordrett noen skjermer over."""
    mal = (Path(__file__).resolve().parents[1] / "maler"
           / "produksjonsomrade.html.j2").read_text(encoding="utf-8")
    flat = " ".join(re.sub(r"\{#.*?#\}", "", mal, flags=re.S).split())
    assert "ikke begrunnelsen" not in flat
    # Forbeholdet om fargen står på /om/#dekning fra 21.10.2026.
    assert "ikke begrunnelsen" not in " ".join(_om().split())


def _raa(felt, fra, til, dato="2026-09-21", kilde="akvakultur",
         endring="endret", eid="31397"):
    """Én changelog-rad i dørens form, for `_lokalitetsendringer()`."""
    return {"observed_at": dato, "forrige_observed_at": "2026-09-14",
            "entity_id": eid, "source": kilde, "field": felt,
            "old_value": fra, "new_value": til, "change_type": endring}


def test_versjonsaarsaken_er_forklaring_og_ikke_egen_rad(monkeypatch):
    """«Samdrift: ja → nei (registeret: samdrift avsluttet)»."""
    monkeypatch.setattr(vesentlighet, "avledede_felt", lambda: {})
    rader = nettsted._lokalitetsendringer([
        _raa("har_samdrift", "True", "False"),
        _raa("versjon_gyldig_fra", "2024-07-15T22:00:00Z",
             "2026-09-19T22:00:00Z"),
        _raa("versjon_aarsak", "COORDINATES", "JOINT_OPERATIONS_ENDED"),
    ], "31397")

    assert [r["kildefelt"] for r in rader] == ["har_samdrift",
                                              "versjon_gyldig_fra"]
    samdrift, versjon = rader
    assert samdrift["klasse"] == "vesentlig"
    assert samdrift["forklaring"] == "samdrift avsluttet"
    assert versjon["klasse"] == "teknisk"
    assert versjon["forklaring"] == "", "vesentlige først"

    html = _side(endringer=[], observert=nettsted._observert_historikk(
        rader, [{"kilde": "akvakultur", "fra": "2026-08-17"}], None))
    flat = " ".join(re.sub(r"<[^>]+>", " ", html).split())
    assert "nei (registeret: samdrift avsluttet )" in flat \
        or "nei (registeret: samdrift avsluttet)" in flat
    assert "Versjonsårsak" not in flat.split("Registerfeltene")[0]


def test_versjonsaarsaken_forklarer_de_tekniske_naar_det_ikke_er_annet(
        monkeypatch):
    monkeypatch.setattr(vesentlighet, "avledede_felt", lambda: {})
    rader = nettsted._lokalitetsendringer([
        _raa("versjon_gyldig_fra", "a", "b"),
        _raa("versjon_aarsak", "IMPORTED", "COORDINATES"),
    ], "31397")
    assert [(r["kildefelt"], r["forklaring"]) for r in rader] == [
        ("versjon_gyldig_fra", "koordinater endret")]


def test_versjonsaarsaken_blir_staaende_naar_den_er_alene(monkeypatch):
    """Ingenting å forklare: raden er fortsatt noe registeret sa."""
    monkeypatch.setattr(vesentlighet, "avledede_felt", lambda: {})
    andre_dag = _raa("har_samdrift", "True", "False", dato="2026-09-28")
    rader = nettsted._lokalitetsendringer([
        andre_dag, _raa("versjon_aarsak", "IMPORTED", "COORDINATES")],
        "31397")
    assert sorted(r["kildefelt"] for r in rader) == ["har_samdrift",
                                                    "versjon_aarsak"]
    assert all(r["forklaring"] == "" for r in rader)


# ---- lokalitetssiden: vesentlig først, forklaringene samlet --------------

FORKLARINGENE = (
    "Datoen er som hovedregel når vi så endringen",
    "Måleseriene telles ikke som endringer.",
    "Laget oppgir ingen mengde",
    "Summen er sha256 av svaret kilden sendte oss den dagen.",
    "er da tillatelsen ble gitt første gang",
    # Endret 04.11.2026 (rødt lag F4): navnet er Fiskeridirektoratets, og
    # «i dag» står bare når Enhetsregisteret bekrefter enheten.
    "er Fiskeridirektoratets</strong>",
    "«I dag» står bare når Enhetsregisteret bekrefter at enheten finnes.",
    "«Journalført senest denne datoen»</strong> er ikke det samme",
    "Navnet står i registerfeltene i registerets egen skrivemåte.",
    # «Tom» fra R1c (03.12.2026): ordet i grafens tegnforklaring.
    "Tom betyr ikke null.",
    "tiltaksgrensa BarentsWatch oppgir uke for uke.",
)


def test_ingen_forklaring_er_slettet_men_flyttet_til_metodesiden():
    """Teksten FLYTTES, den slettes ikke. Fra 20.10.2026 står forklaringene
    som er like på hver lokalitetsside ÉN gang, på /om/#lesing —
    tekstreglene: «Felles forbehold står ett sted». Én setning fra hver."""
    om = " ".join(re.sub(r"<[^>]+>", "", _om()).split())
    for setning in FORKLARINGENE:
        ren = " ".join(re.sub(r"<[^>]+>", "", setning).split())
        assert ren in om, setning


def test_lokalitetssiden_gjentar_ikke_forklaringene_men_lenker_til_dem():
    html = _side()
    flat = " ".join(re.sub(r"<[^>]+>", "", html).split())
    for setning in FORKLARINGENE:
        ren = " ".join(re.sub(r"<[^>]+>", "", setning).split())
        assert ren not in flat, setning
    assert '<a href="/om/#lesing">Slik leser du tallene</a>' in html


def test_sidens_egne_tall_star_der_forklaringen_stod():
    """Antallet måletall som ikke regnes som endringer er DENNE sidens tall,
    og det står — bare når det finnes."""
    med = _side()
    # Bare blank og linjeskift slås sammen: `split()` ville spist tusenskillet.
    assert "regnes ikke som endringer: 1\u00a0284 måletall" in re.sub(r"[ \n]+", " ", med)
    uten = " ".join(_side(maaleserie_rader=0).split())
    assert "regnes ikke som endringer" not in uten


def _post(felt, klasse, dato, kilde="akvakultur", fra="a", til="b"):
    return nettsted._observert_historikk([dict(
        _endringsrader([{"dato": dato, "kilde": kilde, "felt": felt,
                         "fra": fra, "til": til}])[0],
        klasse=klasse)], [], None)[0]


def test_vesentlige_foerst_og_tekniske_samlet_med_antall():
    observert = [
        _post("har_samdrift", "vesentlig", "2026-10-05", fra="True", til="False"),
        _post("versjon_gyldig_fra", "teknisk", "2026-10-05"),
        _post("breddegrad", "teknisk", "2026-09-28", fra="66.0", til="66.0001"),
        _post("kapasitet", "vesentlig", "2019-11-18", fra="3600", til="4680"),
    ]
    html = _side(observert=observert)
    flat = " ".join(html.split())

    a = html.index('class="tallboks tekniske-endringer"')
    hoved = html[html.index('class="tidsakse tidsakse--observert"'):a]
    tekn = html[a:html.index("</details>", a)]
    assert "Samdrift" in hoved and "Kapasitet" in hoved
    assert "Versjon gyldig fra" not in hoved and "Breddegrad" not in hoved
    assert "2 tekniske endringer" in tekn
    assert "Versjon gyldig fra" in tekn and "Breddegrad" in tekn
    # Nyeste først blant de vesentlige.
    assert hoved.index("Samdrift") < hoved.index("Kapasitet")
    # Forklaringene av flagg og tekniske står på metodesiden, med samme
    # terskel som regelen i `vesentlighet`.
    om = " ".join(_om().split())
    assert f"under {visningsord.tall(int(vesentlighet.KOORDINAT_TERSKEL_M))} meter" in om


def test_registerfeltene_er_lukket_som_standard():
    html = _side()
    a = html.index('class="tallboks registerfelt"')
    tag = html[html.rindex("<details", 0, a + 1):html.index(">", a)]
    assert " open" not in tag
    inni = html[a:html.index("</details>", a)]
    assert 'id="akvakultur-register"' in inni
    # Noten om navnet står på metodesiden fra 20.10.2026; boksen lenker dit.
    assert 'href="/om/#lesing-register"' in inni


# Variabler stilarket bruker uten å definere, MED VILJE, og hvor det står
# hvorfor. En ny udefinert variabel feller prøven; det gjør også en som
# blir definert uten å bli strøket herfra.
KJENTE_UDEFINERTE: dict[str, str] = {}


def test_hver_variabel_stilarket_bruker_er_definert():
    """En udefinert `var()` gjør hele deklarasjonen ugyldig når verdien
    regnes ut — uten feilmelding, i nettleseren eller noe annet sted.

    MÅLT 06.10.2026, tre stykker: `--rom-48` tok taket på
    tilstandsspalta med seg, `--fs-16` en skriftstørrelse, og
    `--farge-stripe` radtonen i alle tabeller siden 22.09.2026."""
    rot = Path(__file__).resolve().parents[1]
    css = (rot / "maler" / "stil.css").read_text(encoding="utf-8")
    definert = set(re.findall(r"(--[\w-]+)\s*:", css))
    brukt = set(re.findall(r"var\((--[\w-]+)", css))
    udefinert = brukt - definert
    assert udefinert == set(KJENTE_UDEFINERTE), (
        f"ny udefinert: {sorted(udefinert - set(KJENTE_UDEFINERTE))}, "
        f"nå definert, stryk fra lista: "
        f"{sorted(set(KJENTE_UDEFINERTE) - udefinert)}")
    for hvor in KJENTE_UDEFINERTE.values():
        notat = (rot / hvor).read_text(encoding="utf-8")
        assert all(v in notat for v in KJENTE_UDEFINERTE), hvor


def _ny_lokalitet(aarsak="NEW_SITE", eid="45302", dato="2026-08-31"):
    felt = ["navn", "kommune", "fylke", "kapasitet", "har_samdrift",
            "versjon_gyldig_fra", "forste_klarering"]
    rader = [_raa(f, None, "x", dato=dato, endring="ny", eid=eid) for f in felt]
    rader.append(_raa("versjon_aarsak", None, aarsak, dato=dato,
                      endring="ny", eid=eid))
    return rader


def test_en_ny_lokalitet_er_en_hendelse(monkeypatch):
    """45302: 25 rader i tidslinja, og «(registeret: ny lokalitet)» på
    24 av dem. Nå én hendelse, med forklaringen én gang."""
    monkeypatch.setattr(vesentlighet, "avledede_felt", lambda: {})
    rader = nettsted._lokalitetsendringer(_ny_lokalitet(), "45302")
    assert len(rader) == 1
    [r] = rader
    assert r["etikett"] == "Ny lokalitet registrert"
    assert r["samlet"] == 7, "versjonsårsaken er forklaring, ikke et felt"
    assert r["klasse"] == "vesentlig"
    assert r["forklaring"] == "ny lokalitet"

    html = _side(endringer=[], observert=nettsted._observert_historikk(
        rader, [{"kilde": "akvakultur", "fra": "2026-08-17"}], None))
    flat = " ".join(re.sub(r"<[^>]+>", " ", html).split())
    assert flat.count("Ny lokalitet registrert") == 1
    assert "7 felt oppgitt første gang" in flat
    assert flat.count("registeret: ny lokalitet") == 1


def test_uten_registerets_ord_er_den_bare_ny_for_oss(monkeypatch):
    """«Registrert» krever `NEW_SITE`. Uten den vet vi bare at
    oppføringen er ny i VÅRT utvalg — ukesidens ord."""
    monkeypatch.setattr(vesentlighet, "avledede_felt", lambda: {})
    [r] = nettsted._lokalitetsendringer(_ny_lokalitet("IMPORTED"), "45302")
    assert r["etikett"] == "Ny i vårt utvalg"


def test_en_ny_tillatelse_paa_lokaliteten_er_en_hendelse(monkeypatch):
    """45307 fikk 85 rader for fem tillatelser."""
    monkeypatch.setattr(vesentlighet, "avledede_felt", lambda: {})
    rader = []
    for nr in ("VL-B-0012", "VL-B-0013"):
        rader += [_raa(f, None, "x", kilde="eierskap", endring="ny", eid=nr)
                  for f in ("eier_navn", "eier_orgnr", "kapasitet")]
    ut = nettsted._lokalitetsendringer(rader, "45307")
    assert [(r["gjelder"], r["etikett"], r["samlet"]) for r in ut] == [
        ("tillatelse VL-B-0012", "Ny i vårt utvalg", 3),
        ("tillatelse VL-B-0013", "Ny i vårt utvalg", 3)]


def test_versjonsaarsaken_staar_hoyst_en_gang_per_lokalitet_og_dag(monkeypatch):
    monkeypatch.setattr(vesentlighet, "avledede_felt", lambda: {})
    rader = nettsted._lokalitetsendringer([
        _raa("breddegrad", "62.116567", "62.11595"),
        _raa("lengdegrad", "5.420717", "5.4173"),
        _raa("har_samdrift", "True", "False"),
        _raa("versjon_aarsak", "IMPORTED", "COORDINATES"),
    ], "31397")
    assert sum(1 for r in rader if r["forklaring"]) == 1
    assert rader[0]["forklaring"] == "koordinater endret"


def test_om_siden_lenker_til_fontlisensen():
    """OFL 1.1 krever at lisensteksten følger fonten. `skriv_fonter()`
    legger den på /newsreader-OFL.txt, men en fil ingen vet om er en
    fil ingen finner — og da er plikten oppfylt på papiret bare."""
    flat = " ".join(_om().split())
    assert "SIL Open Font License 1.1" in flat
    assert 'href="/newsreader-OFL.txt"' in flat
    assert "Newsreader" in flat


def test_laanelista_peker_paa_filer_som_faktisk_skrives(tmp_path):
    """En lenke i lisenstabellen som gir 404 er verre enn ingen lenke:
    den sier at teksten finnes."""
    nettsted.skriv_stil(tmp_path)
    nettsted.skriv_fonter(tmp_path)
    nettsted.skriv_bilder(tmp_path)
    for l in nettsted.VAART_LAAN:
        # TOM STI BETYR at lisensen ikke krever at teksten følger med.
        # Raden står likevel — se docs/LISENSKJEDE.md merknad G — og
        # prøven skal ikke kreve en fil som ikke skal finnes.
        if not l["sti"]:
            continue
        # EN ABSOLUTT ADRESSE ER IKKE VÅR FIL. CC BY-teksten ligger hos
        # Creative Commons, og lisensen krever en LENKE til den, ikke en
        # kopi. Prøven gjelder det vi selv skriver ut.
        if l["sti"].startswith("http"):
            continue
        assert (tmp_path / l["sti"].lstrip("/")).exists(), l["sti"]


def test_laanelista_lenker_bare_til_egne_filer_eller_ekte_adresser(tmp_path):
    """En `sti` er enten vår egen fil eller en absolutt adresse.

    En relativ sti som ikke finnes gir 404, og en 404 sier at teksten
    finnes. Prøven over dekker den ene halvdelen; denne dekker at det
    ikke finnes en tredje form.
    """
    for l in nettsted.VAART_LAAN:
        assert l["sti"] == "" or l["sti"].startswith(("/", "http")), l


# ---- eiere kilden kaller personer -------------------------------------
#
# Tre ledd stiller SAMME spørsmål til kilden: `fetch()` lar være å
# hente raden, `personeier()` lar være å lage en selskapsside, og
# `_eierrad()` lar være å skrive navnet. Leddene finnes fordi et
# snapshot skrives én gang og leses i årevis — et gammelt snapshot kan
# bære en rad dagens kode aldri ville hentet.

def _till(**over):
    d = {"eier_navn": "SALMAR OPPDRETT AS", "eier_orgnr": "928957489",
         "eier_type": "LimitedLiabilityCompany", "tillatelse_type": "KOMM-MATF",
         "kapasitet": "1022.0", "kapasitet_enhet": "TN",
         "tildelt_tid": "2004-09-29T00:00:00Z", "tildelt_navn": "SALMAR NORD AS"}
    d.update(over)
    return d


def test_eier_som_er_personform_faar_ikke_navnet_sitt_skrevet():
    """MÅLT 21.09.2026: H-FJ-0018 er et partrederi (PRE). Mandagens
    snapshot ble skrevet av kode fra før 16.09 og har ingen
    `organisasjonsform`-rad for den, så lesedøra har ingenting å bite
    i. `eier_type` har den, og det er kildens felt."""
    rad = nettsted._eierrad("H-FJ-0018", _till(
        eier_type="JointlyOwnedShippingCompany",
        eier_navn="PARTREDERIET NOEN NAVNGITTE MENNESKER ANS",
        tildelt_navn="PARTREDERIET NOEN NAVNGITTE MENNESKER ANS",
        eier_orgnr="954744469"))
    assert rad["eier_navn"] == nettsted.EIER_PERSONFORM
    assert rad["eier_felt"] == nettsted.EIER_PERSONFORM_FELT
    assert rad["eier_orgnr"] == ""
    assert rad["tildelt_navn"] == ""
    # Tillatelsen forsvinner IKKE. En utelatt rad ville vist 9 av 10
    # tillatelser uten å si det.
    assert rad["nr"] == "H-FJ-0018"
    # Ordet siden viser, og registerets etikett ved siden av (R1c).
    assert rad["type"] == "kommersiell, matfisk"
    assert rad["type_kode"] == "KOMM-MATF"


def test_vanlig_eier_er_uberoert():
    rad = nettsted._eierrad("T-D-0009", _till())
    assert rad["eier_navn"] == "SALMAR OPPDRETT AS"
    assert rad["eier_felt"] == "eier_navn"
    assert rad["tildelt_navn"] == "SALMAR NORD AS"


def test_alle_personformene_treffer_samme_ledd():
    """Lista er kildens, ikke vår. Kopieres den hit, er det to lister
    som skal si det samme — formen F6 og F7 hadde."""
    from sources.eierskap import FORM_KART
    from core import persondata
    for type_, kode in FORM_KART.items():
        rad = nettsted._eierrad("X", _till(eier_type=type_))
        skjult = rad["eier_navn"] == nettsted.EIER_PERSONFORM
        assert skjult == persondata.er_personform(kode), (type_, kode)


# ---- et TILDELT navn med personform vises ikke ------------------------
#
# MÅLT 05.10.2026 mot havbruk-radar-data: 14 lokalitetssider bar et
# `tildelt_navn` som endte på ANS, og porten slapp dem gjennom på en
# kvittering. Regelen er organisasjonsformen + `er_personform()`, ikke en
# liste navn — fiksturen under bruker et navn som ikke finnes i dataene.

def _tildelt_til_personform():
    return _till(tildelt_navn="TESTVIK OG STRAUM ANS",
                 tildelt_orgnr="987654321")


def test_tildelt_personform_byttes_mot_formen():
    import publiseringsvakt as vakt

    rad = nettsted._eierrad("T-D-0009", _tildelt_til_personform())
    assert rad["tildelt_navn"] == "ANS (navn ikke vist)"
    assert rad["tildelt_felt"] == vakt.SKJULT_NAVN_FELT
    # Orgnummeret går med: står det igjen, er navnet ett oppslag unna.
    assert rad["tildelt_orgnr"] == ""
    # Innehaveren i dag er et AS, og den står.
    assert rad["eier_navn"] == "SALMAR OPPDRETT AS"


def test_tildelt_personform_naar_ikke_sida_og_porten_teller_null():
    """Hele veien: rendret side, så porten. Ingen personform-funn, ingen
    ukjent_navn, og verken navnet, orgnummeret eller en lenke står."""
    import publiseringsvakt as vakt

    till = nettsted._eierrad("T-D-0009", _tildelt_til_personform())
    side = _side(tillatelser=[till])
    assert "TESTVIK" not in side
    assert "987654321" not in side
    assert "/selskap/987654321/" not in side
    assert "ANS (navn ikke vist)" in side

    # Hvitelista som om alt annet på sida var gjort rede for — men den
    # skjulte teksten skal ikke trenge å stå der.
    navn_ok = ({n for f, n in vakt.felt_verdier(side)
                if f != vakt.SKJULT_NAVN_FELT} | set(vakt.navn_i(side)))
    navn_ok.discard("ANS (navn ikke vist)")
    orgnr_ok = set(vakt.NI_SIFFER.findall(side))
    funn = vakt.gransk_tekst(side, orgnr_ok, navn_ok, fil="index.html",
                             tvetydige={"DA"})
    assert funn == []


# ---- regelen er SNUDD: et navn vises bare som positivt organisasjon ---
#
# Én fikstur per klasse fra målingen 05.10.2026 mot ekte data. Alle navn
# er fiktive.

SKJULT = "(navn ikke vist)"


@pytest.mark.parametrize("navn, orgnr, former, vist", [
    # person: «ETTERNAVN, FORNAVN», uten orgnr
    ("TESTVIK, KARI ANNE", "", {}, False),
    ("TESTVIK, KARI, STRAUMEN", "", {}, False),
    # person med orgnr: trolig ENK, form ukjent — og form kjent som ENK
    ("KARI ANNE TESTVIK", "987654321", {}, False),
    ("KARI ANNE TESTVIK", "987654321", {"987654321": {"ENK"}}, False),
    # personform i navnet
    ("TESTVIK OG STRAUM ANS", "987654321", {}, False),
    # selskap uten endelse: koden står først, i midten, eller stavet
    ("AS TESTLAKS", "987654321", {}, True),
    ("KS TESTFISK", "987654321", {}, True),
    ("TESTFORSKING AS AVD MARIN", "987654321", {}, True),
    ("TESTVIK FISKEOPPDRETT A/S", "987654321", {}, True),
    ("TESTVIK LAKS A.S", "987654321", {}, True),
    ("TESTMAR A.S.", "987654321", {}, True),
    # annet: offentlig/stiftelse — vises bare med en form fra registeret
    ("TESTLAND FYLKESKOMMUNE", "987654321", {}, False),
    ("TESTLAND FYLKESKOMMUNE", "987654321", {"987654321": {"FYLK"}}, True),
    ("STIFTELSEN TESTINSTITUTT", "987654321",
     {"987654321": {"Foundation"}}, True),
    # registeret sier personlig: vinner over en AS-endelse
    ("TESTVIK AS", "987654321", {"987654321": {"Person"}}, False),
])
def test_tildelt_vises_bare_som_organisasjon(navn, orgnr, former, vist):
    rad = nettsted._eierrad("T-D-0009", _till(
        tildelt_navn=navn, tildelt_orgnr=orgnr), former)
    if vist:
        assert (rad["tildelt_navn"], rad["tildelt_orgnr"]) == (navn, orgnr)
        assert rad["tildelt_felt"] == "tildelt_navn"
    else:
        assert rad["tildelt_navn"].endswith(SKJULT)
        assert rad["tildelt_orgnr"] == ""


def test_personnavn_naar_ikke_sida():
    till = nettsted._eierrad("T-D-0009", _till(
        tildelt_navn="TESTVIK, KARI ANNE", tildelt_orgnr=""))
    side = _side(tillatelser=[till])
    assert "TESTVIK, KARI" not in side
    assert SKJULT in side


def test_mottaker_uten_organisasjonsform_vises_ikke():
    poster = nettsted._oppgitt_historikk({}, [], [
        {"dato": "2018-03-13", "tillatelse": "T-D-0009",
         "mottaker_navn": "TESTVIK, KARI ANNE", "mottaker_orgnr": ""},
        {"dato": "2019-03-13", "tillatelse": "T-D-0009",
         "mottaker_navn": "TESTLAND FYLKESKOMMUNE",
         "mottaker_orgnr": "987654321"}],
        {"987654321": frozenset({"FYLK"})})
    assert [p["navn"] for p in poster] == [SKJULT, "TESTLAND FYLKESKOMMUNE"]


def test_mottaker_med_personform_vises_ikke():
    poster = nettsted._oppgitt_historikk({}, [], [{
        "dato": "2018-03-13", "tillatelse": "T-D-0009",
        "mottaker_navn": "TESTVIK OG STRAUM DA",
        "mottaker_orgnr": "987654321"}])
    assert [p["navn"] for p in poster] == ["DA (navn ikke vist)"]
    assert poster[0]["orgnr"] == ""


def test_navnet_staar_ikke_paa_sida(tmp_path):
    """Porten leser utputtet. Denne leser malen — samme spørsmål, ett
    ledd tidligere, slik at et brudd har et navn før det har et funn."""
    html = _side(tillatelser=[nettsted._eierrad("H-FJ-0018", _till(
        eier_type="JointlyOwnedShippingCompany",
        eier_navn="PARTREDERIET HEMMELIG ANS",
        tildelt_navn="PARTREDERIET HEMMELIG ANS"))])
    assert "PARTREDERIET HEMMELIG" not in html
    assert nettsted.EIER_PERSONFORM in html
    assert "H-FJ-0018" in html


# ---- blokkene i grunnmalen ---------------------------------------------
#
# Jinja IGNORERER en `{% block %}` som grunnmalen ikke har. Det er ikke
# en feil i Jinja — en mal kan arve fra flere — men følgen her er stille
# og stor: da `hero` ble til `toppinnhold` 22.09.2026, rendret forsiden
# fortsatt, bare uten heroen. Ingenting kastet, og bygget var grønt.

def test_malene_bruker_bare_blokker_grunnmalen_har():
    """Driftvakten. En blokk som ikke finnes i grunnmalen rendres ikke,
    og den som skrev den får ingen beskjed — hele seksjonen forsvinner
    bare. MÅLT: det skjedde med forsidens hero."""
    kommentar = re.compile(r"\{#.*?#\}", re.S)
    blokk = re.compile(r"\{%-?\s*block\s+([a-z_]+)")

    grunn = kommentar.sub("", (nettsted.MALER / "base.html.j2")
                          .read_text(encoding="utf-8"))
    tillatt = set(blokk.findall(grunn))
    assert tillatt, "grunnmalen har ingen blokker — er arven byttet ut?"

    feil = []
    for sti in sorted(nettsted.MALER.glob("*.html.j2")):
        tekst = kommentar.sub("", sti.read_text(encoding="utf-8"))
        if "{% extends" not in tekst:
            continue
        for navn in blokk.findall(tekst):
            if navn not in tillatt:
                feil.append(f"{sti.name}: {{% block {navn} %}} finnes ikke "
                            f"i base.html.j2 — innholdet rendres aldri")
    assert not feil, "\n".join(feil)


# ---- de to lekkasjene porten fant 22.09.2026 ---------------------------
#
# Begge ble innført av designrunden, og begge ble stoppet av
# publiseringsvakten før noe gikk ut. Prøvene under er der for at de
# ikke skal kunne komme tilbake stille.

def test_en_personform_navngis_ikke_i_overskriften():
    """MÅLT: porten stoppet publiseringen på lokalitet 11593, der
    navnet til innehaveren av H-FJ-0018 — en personform — sto i det nye
    «Innehaver»-feltet i overskriften mens tabellraden under sa
    «eieren er en personform».

    NAVNET STÅR IKKE HER, og det er ikke pynt: et personformnavn i et
    offentlig repo er nøyaktig det regel 3 handler om. Nummeret er en
    tillatelse i et offentlig register og peker på raden for den som
    vil etterprøve.

    `_eierrad()` stilte spørsmålet; den nye veien til det samme navnet
    gjorde ikke. To steder som skal si det samme om hvem vi ikke
    navngir, er formen F6 og F7 hadde — og her er prisen et navngitt
    menneske på en offentlig side. Regel 3."""
    # `UnlimitedLiabilityCompany` er pub-aquas ord for ANS, og
    # `FORM_KART` oversetter det. Verdien er kildens egen, ikke en vi
    # fant på: det var nøyaktig denne som sto på lokalitet 11593.
    person = {"N-T-0001": {"eier_navn": "PARTREDERIET BRØDRENE X ANS",
                           "eier_orgnr": "912345678",
                           "eier_type": "UnlimitedLiabilityCompany"}}
    sel = nettsted._lokalitetens_selskap(person, [], person)
    assert sel["personform"] is True
    assert sel["navn"] == nettsted.EIER_PERSONFORM
    assert "PARTREDERIET" not in sel["navn"]
    assert sel["url"] == "" and sel["orgnr"] == ""
    # Og antallet forsvinner ikke: raden står, navnet gjør ikke.
    assert sel["antall"] == 1

    html = _side(selskap=sel)
    assert "PARTREDERIET" not in html
    assert nettsted.EIER_PERSONFORM in html


def test_en_tankestrek_er_ikke_et_navn():
    """MÅLT: porten stoppet fire lokalitetssider med
    `ukjent_navn — «W» 1 tegn`. Verdien var tankestreken, i en celle
    merket `data-felt="eier_navn"` fordi changelog-raden gjaldt det
    feltet og den gamle verdien var tom.

    En tankestrek er ikke et ukjent selskap; den er fraværet av et.
    Samme regel som `EIER_UKJENT_FELT` har hatt siden 19.09."""
    assert nettsted.feltmerke("SALMAR AS", "eier_navn") == "eier_navn"
    assert nettsted.feltmerke("", "eier_navn") == nettsted.VERDI_MANGLER_FELT
    assert nettsted.feltmerke(None, "eier_navn") == nettsted.VERDI_MANGLER_FELT
    assert nettsted.feltmerke("  ", "eier_navn") == nettsted.VERDI_MANGLER_FELT

    poster = nettsted._observert_historikk(
        _endringsrader([{"dato": "2026-09-14", "felt": "eier_navn",
                         "fra": "", "til": "SALMAR AS",
                         "kilde": "eierskap"}]),
        [{"kilde": "eierskap", "fra": "2026-09-02"}], None)
    assert poster[0]["fra_felt"] == nettsted.VERDI_MANGLER_FELT
    assert poster[0]["til_felt"] == "eier_navn"


def test_porten_ser_ikke_tankestreken_som_et_ukjent_navn():
    """Oppførselen, ikke bare funksjonen: den rendrede siden skal ikke
    gi `ukjent_navn` på en tom verdi."""
    import publiseringsvakt as vakt

    html = _side(endringer=[{
        "dato": "2026-09-14", "gjelder": "lokaliteten", "kilde": "eierskap",
        "felt": "eier_navn", "fra": "", "til": "SALMAR OPPDRETT AS",
    }])
    navn_ok = {vakt.navnenoekkel(n) for n in
               ("OTERNESET", "SALMAR OPPDRETT AS", "SALMAR NORD AS",
                "SALMAR FARMING AS")}
    orgnr_ok = {"928957489", "966840528"}
    funn = [f for f in vakt.gransk_tekst(html, orgnr_ok, navn_ok)
            if f.slag == "ukjent_navn"]
    assert funn == [], funn


# ========================================= én beslutning, én hendelse
#
# MÅLT uke 39: 362 rader i `akvakultur.prodomraade_status`, fordelt på
# fire produksjonsområder som hver fikk én ny farge. Se
# `nettsted.SAMLES_PER_OMRAADE`.

def _felles_stubb(**overstyr):
    """En `Felles` med bare det `les_endringsuker()` faktisk leser.

    `SimpleNamespace` og ikke den ekte dataklassen, som de andre
    stubbene i denne fila: testen skal falle hvis funksjonen begynner å
    lese et felt den ikke leste før, ikke bare fylles ut med nuller.
    """
    from types import SimpleNamespace

    grunn = dict(akva={}, enhet={}, eierskap={}, po_navn={},
                 tillatelser_per_eier={}, vilkaar={},
                 bevegelse=pl.DataFrame([]))
    grunn.update(overstyr)
    return SimpleNamespace(**grunn)


def _po_rad(loknr, gammel, ny, dato="2026-09-21"):
    return {"entity_id": loknr, "entity_type": "lokalitet",
            "entity_name": f"LOK {loknr}", "field": "prodomraade_status",
            "old_value": gammel, "new_value": ny, "change_type": "endret",
            "source": "akvakultur", "observed_at": dato,
            "forrige_observed_at": "2026-09-14", "forrige_fetched_at": "",
            "published_at": "", "forrige_published_at": ""}


def test_en_omradebeslutning_blir_en_hendelse(monkeypatch):
    """Fargen er en egenskap ved OMRÅDET, ført på hver lokalitet av
    registeret. Tre rader fra samme område er ett vedtak."""
    felles = _felles_stubb(
        akva={"1": {"navn": "A", "prodomraade_kode": "4"},
              "2": {"navn": "B", "prodomraade_kode": "4"},
              "3": {"navn": "C", "prodomraade_kode": "9"}},
        po_navn={"4": "Nordhordland til Stadt", "9": "Vestfjorden"},
        bevegelse=pl.DataFrame([_po_rad("1", "ROD", "GUL"),
                                _po_rad("2", "ROD", "GUL"),
                                _po_rad("3", "GRONN", "GUL")]))

    [uke] = nettsted.les_endringsuker(felles)

    trafikk = [h for h in uke["hendelser"] if h["type"] == "trafikklys"]
    assert len(trafikk) == 2, "to områder, ikke tre lokaliteter"
    assert {h["gjelder"] for h in trafikk} == {"Nordhordland til Stadt",
                                               "Vestfjorden"}
    assert {h["omfang"] for h in trafikk} == {2, 1}


def test_ubelagt_ukentlig_kilde_staar_ikke_i_ukesendringene():
    """En UBELAGT kilde med `partisjonering = "henting"` er ukentlig OG
    uten vilkår. Den skal ikke stå i uka — `unntaksvekst` gjorde det
    før 08.10.2026."""
    rad = dict(_po_rad("1", "ROD", "GUL"), source="unntaksvekst",
               field="resultat", entity_id="2025/1|ANDAL|PO3")
    felles = _felles_stubb(vilkaar={"unntaksvekst": None},
                           bevegelse=pl.DataFrame([rad]))
    uker = nettsted.les_endringsuker(felles)
    assert not any(h for u in uker for h in u["hendelser"]), uker


def test_ikke_publisert_kilde_slipper_ikke_gjennom_doren(monkeypatch):
    """`unntaksvekst` er belagt og ukentlig, og arkiveres hver uke. Fra
    10.10.2026 står den likevel ingen steder på nettstedet: radene
    stoppes i `_les_beveg()`, før uke, feed og sider leser dem."""
    rader = [_po_rad("1", "ROD", "GUL"),
             dict(_po_rad("1", "ROD", "GUL"), source="unntaksvekst",
                  field="resultat", entity_id="2025/1|ANDAL|PO3")]
    ut = _gjennom_doren(monkeypatch, rader)
    assert ut["source"].to_list() == ["akvakultur"]


def test_ila_og_pd_slipper_ikke_gjennom_doren_men_resten_av_lusetall_gjor(
        monkeypatch):
    """Fra 04.11.2026 vises ikke `har_ila`/`har_pd`, heller ikke bakover.
    Paret stoppes og ikke kilden: et annet lusetallfelt kommer gjennom."""
    lus = dict(_po_rad("10839", "False", "True"), source="lusetall",
               entity_type="lokalitet", observed_at="2024-05-27",
               forrige_observed_at="2024-05-20")
    rader = [_po_rad("1", "ROD", "GUL"),
             dict(lus, field="har_ila"), dict(lus, field="har_pd"),
             dict(lus, field="har_rensefisk")]
    ut = _gjennom_doren(monkeypatch, rader)
    assert sorted(zip(ut["source"], ut["field"])) == [
        ("akvakultur", "prodomraade_status"), ("lusetall", "har_rensefisk")]


def test_ulik_overgang_i_samme_omrade_er_to_hendelser():
    """Nøkkelen er (område, fra, til). To områder som begge gikk til
    gult fra hver sin farge, er to vedtak — og to lokaliteter i samme
    område som gikk hver sin vei, er det også."""
    felles = _felles_stubb(
        akva={"1": {"navn": "A", "prodomraade_kode": "4"},
              "2": {"navn": "B", "prodomraade_kode": "4"}},
        po_navn={"4": "Nordhordland til Stadt"},
        bevegelse=pl.DataFrame([_po_rad("1", "ROD", "GUL"),
                                _po_rad("2", "GRONN", "GUL")]))

    [uke] = nettsted.les_endringsuker(felles)

    assert len([h for h in uke["hendelser"] if h["type"] == "trafikklys"]) == 2


def test_felt_som_kom_telles_ikke_som_ukas_endring():
    """«Felt oppgitt første gang» står i tabellen og ikke i tallet. At
    en kilde begynner å oppgi et felt, er en opplysning om
    rapporteringen — ikke en hendelse i havbruket.

    KILDEN ER `akvakultur` og ikke `enhetsregisteret`, og det er ikke
    tilfeldig: fra 24.09.2026 er hele Enhetsregisteret selskapsdata i en
    egen del, og en prøve på den kilden ville målt DEN regelen i stedet
    for denne. Se `EGEN_DEL_KILDER`.
    """
    rad = {"entity_id": "31397", "entity_type": "lokalitet",
           "entity_name": "OTERNESET", "field": "kapasitet",
           "old_value": None, "new_value": "3120",
           "change_type": nettsted.diff.FELT_NY, "source": "akvakultur",
           "observed_at": "2026-09-21", "forrige_observed_at": "2026-09-14",
           "forrige_fetched_at": "", "published_at": "",
           "forrige_published_at": ""}
    felles = _felles_stubb(
        akva={"31397": {"navn": "OTERNESET", "kommune": "HARSTAD",
                        "prodomraade_kode": ""}},
        bevegelse=pl.DataFrame([rad]))

    [uke] = nettsted.les_endringsuker(felles)

    assert uke["antall_rader"] == 1, "raden står"
    assert uke["antall"] == 0, "men den telles ikke"
    assert uke["utenfor_tellingen"] == 1


# ================================ bokføring og avledede felt
#
# Anvendelse av «en hendelse er ikke en rad», ikke en ny regel. To slags
# felt som ser ut som bevegelse og ikke er det:
#
#   bokføring    sier noe om RAPPORTERINGEN, ikke om entiteten
#   avledet av   endrer seg fordi et annet felt endret seg
#
# Kilden deklarerer begge. Prøvene navngir ingen ekte kilde: de bygger
# en, nettopp for at mekanismen skal prøves og ikke dagens innhold.

class KildeMedBokforing(Source):
    """En ukentlig kilde med ett bokføringsfelt og ett avledet felt."""

    name = "falsk_ukentlig"
    entity_type = "lokalitet"
    partisjonering = "henting"
    attribusjon = ("Oppdiktet kilde i prøven.",)
    bokforing = ("rapport_tid",)
    avledet_av = {"antall_ting": "har_ting"}

    def fetch(self, kjoredato):
        return {}

    def parse(self, raw, observed_at):
        return []


def _falsk_rad(felt, fra, til, loknr="1", dato="2026-09-15",
               forrige="2026-09-10"):
    return {"entity_id": loknr, "entity_type": "lokalitet",
            "entity_name": f"LOK {loknr}", "field": felt,
            "old_value": fra, "new_value": til, "change_type": "endret",
            "source": KildeMedBokforing.name, "observed_at": dato,
            "forrige_observed_at": forrige, "forrige_fetched_at": "",
            "published_at": "", "forrige_published_at": ""}


def _gjennom_doren(monkeypatch, rader):
    """Radene slik NETTSTEDET leser dem — gjennom `_les_beveg()`.

    Døra og ikke en direkte ramme: det er ett sted changeloggen leses,
    og en prøve som gikk rundt den ville stått grønn den dagen filteret
    havnet på feil side av den.
    """
    from core import registry

    monkeypatch.setattr(registry, "discover", lambda: [KildeMedBokforing()])
    monkeypatch.setattr(nettsted.changelog, "les_alt",
                        lambda **k: pl.DataFrame(rader))
    monkeypatch.setattr(nettsted.changelog, "merk_utvalgsutvidelse",
                        lambda r: r)
    monkeypatch.setattr(nettsted.changelog, "merk_feltbevegelse",
                        lambda r, kilder=(): r)
    for buffer in (nettsted._les_beveg, nettsted._bokforingsfelt,
                   nettsted._avledede_felt):
        buffer.cache_clear()
    try:
        return nettsted._les_beveg()
    finally:
        for buffer in (nettsted._les_beveg, nettsted._bokforingsfelt,
                       nettsted._avledede_felt):
            buffer.cache_clear()


def _falsk_felles(beveg, **overstyr):
    return _felles_stubb(
        akva={"1": {"navn": "LOK 1", "prodomraade_kode": ""}},
        bevegelse=beveg, **overstyr)


def test_et_bokforingsfelt_teller_ikke_i_ukas_tall(monkeypatch):
    """«Da rapporterte de sist» er en opplysning om rapporteringen.

    Raden blir liggende i changeloggen — append-only — og forsvinner ved
    LESING, som `utvalgsutvidelse` og persondata gjør.
    """
    rader = [_falsk_rad("rapport_tid", "2026-09-08", "2026-09-14")]
    beveg = _gjennom_doren(monkeypatch, rader)

    assert beveg.height == 0, "bokføringsraden skal være ute av lesingen"

    monkeypatch.setattr(nettsted, "ukentlige_kilder",
                        lambda: frozenset({KildeMedBokforing.name}))
    assert nettsted.les_endringsuker(_falsk_felles(beveg)) == []


def test_bokforingsfeltet_staar_fortsatt_i_changeloggen(monkeypatch):
    """Filteret er en lesedør, ikke en opprydding."""
    rader = [_falsk_rad("rapport_tid", "a", "b")]
    from core import registry

    monkeypatch.setattr(registry, "discover", lambda: [KildeMedBokforing()])
    monkeypatch.setattr(nettsted.changelog, "les_alt",
                        lambda **k: pl.DataFrame(rader))
    assert nettsted.changelog.les_alt().height == 1


def test_et_avledet_felt_i_samme_par_er_en_hendelse(monkeypatch):
    """`antall_ting` endret seg FORDI `har_ting` gjorde det.

    Samme lokalitet, samme par av øyeblikksbilder: én hendelse. Samme
    form som `SAMLES_PER_OMRAADE` — én ting som skjedde, skrevet én gang
    per rad kilden har.
    """
    rader = [_falsk_rad("har_ting", "Nei", "Ja"),
             _falsk_rad("antall_ting", "0", "1")]
    beveg = _gjennom_doren(monkeypatch, rader)
    assert beveg.height == 2, "begge radene leses"

    monkeypatch.setattr(nettsted, "ukentlige_kilder",
                        lambda: frozenset({KildeMedBokforing.name}))
    [uke] = nettsted.les_endringsuker(_falsk_felles(beveg))

    # `antall_rader` er TABELLRADER etter sammenslåing, ikke
    # changelog-rader — uke 39 var 812 rader og 453 tabellrader. To
    # leste rader blir da én rad og én hendelse, som for et
    # områdevedtak.
    assert uke["antall_rader"] == 1
    assert uke["antall"] == 1, "én hendelse"
    # Og det er GRUNNFELTET som står, ikke det avledede: «har_ting:
    # Nei -> Ja» er hva som skjedde.
    assert [h["felt"] for h in uke["hendelser"]] == ["har_ting"]


def test_et_avledet_felt_alene_er_sin_egen_hendelse(monkeypatch):
    """Endrer bare det avledede feltet seg, er det ikke et duplikat av
    noe — og da skal det telles. Regelen er «i samme par», ikke «aldri»."""
    rader = [_falsk_rad("antall_ting", "1", "2")]
    beveg = _gjennom_doren(monkeypatch, rader)

    monkeypatch.setattr(nettsted, "ukentlige_kilder",
                        lambda: frozenset({KildeMedBokforing.name}))
    [uke] = nettsted.les_endringsuker(_falsk_felles(beveg))

    assert uke["antall"] == 1
    assert [h["felt"] for h in uke["hendelser"]] == ["antall_ting"]


def test_avledet_i_ULIKE_par_er_to_hendelser(monkeypatch):
    """Nøkkelen har med paret av øyeblikksbilder. To uker der først
    flagget og siden tallet endret seg, er to ting som skjedde."""
    rader = [_falsk_rad("har_ting", "Nei", "Ja"),
             _falsk_rad("antall_ting", "0", "1",
                        dato="2026-09-22", forrige="2026-09-15")]
    beveg = _gjennom_doren(monkeypatch, rader)

    monkeypatch.setattr(nettsted, "ukentlige_kilder",
                        lambda: frozenset({KildeMedBokforing.name}))
    uker = nettsted.les_endringsuker(_falsk_felles(beveg))

    assert sum(u["antall"] for u in uker) == 2


def test_hele_kilden_i_egen_del_teller_som_egen_del(monkeypatch):
    """`ny`/`borte` slo kildens egen regel, også når HELE kilden hører
    hjemme i den egne delen. MÅLT uke 39: 22 av 24 «Ute av vårt utvalg»
    var selskaper som byttet næringskode ut av søket vårt."""
    assert nettsted.EGEN_DEL_KILDER, "ingen kilde er i en egen del"
    kilde = sorted(nettsted.EGEN_DEL_KILDER)[0]
    for endring in ("ny", "borte", "endret", nettsted.diff.FELT_NY,
                    nettsted.diff.FELT_BORTE):
        assert nettsted.endringstype(kilde, "navn", endring) in nettsted.EGEN_DEL
    # En kilde som IKKE er det, er urørt.
    assert nettsted.endringstype("eierskap", "eier_navn", "borte") == "borte"


def test_borte_raden_henter_etiketten_fra_endringstyper():
    """Ett sted. Fram til 24.09 sto «Ute av registeret» i raden mens
    tabellen sa «Ute av vårt utvalg» — og det var raden som bar den
    påstanden 23.09-målingen hadde forkastet."""
    kilde = (Path(__file__).resolve().parents[1] / "nettsted.py"
             ).read_text(encoding="utf-8")
    assert '"type_navn": "Ute av registeret"' not in kilde
    rad = {"entity_id": "1", "entity_type": "tillatelse",
           "entity_name": "T-G-0008", "field": "eier_navn",
           "old_value": "A", "new_value": None, "change_type": "borte",
           "source": "eierskap", "observed_at": "2026-09-21",
           "forrige_observed_at": "2026-09-14", "forrige_fetched_at": "",
           "published_at": "", "forrige_published_at": ""}
    h = nettsted._hendelse(rad, _felles_stubb())
    assert h["type_navn"] == "Ute av vårt utvalg"
    assert h["anonym"] is True, "en borte-rad navngis fortsatt ikke"


def test_lenka_teller_det_samme_som_oppsummeringen(monkeypatch):
    """«Alle N endringene … selskapsdata medregnet» skal si det
    oppsummeringen sier pluss selskapsdataene — ikke radtallet.

    Radtallet rommer også de radene som med vilje ikke telles (felt som
    kom eller gikk), og en lenke som kalte dem endringer ville motsagt
    tabellen den står under.
    """
    rader = [
        # Én ekte endring.
        {"entity_id": "31397", "entity_type": "lokalitet",
         "entity_name": "OTERNESET", "field": "kapasitet",
         "old_value": "1", "new_value": "2", "change_type": "endret",
         "source": "akvakultur", "observed_at": "2026-09-21",
         "forrige_observed_at": "2026-09-14", "forrige_fetched_at": "",
         "published_at": "", "forrige_published_at": ""},
        # Ett felt som kom: står i tabellen, telles ikke.
        {"entity_id": "31397", "entity_type": "lokalitet",
         "entity_name": "OTERNESET", "field": "fylke",
         "old_value": None, "new_value": "TROMS",
         "change_type": nettsted.diff.FELT_NY, "source": "akvakultur",
         "observed_at": "2026-09-21", "forrige_observed_at": "2026-09-14",
         "forrige_fetched_at": "", "published_at": "",
         "forrige_published_at": ""},
        # Én selskapsdatarad: står for seg, medregnet i lenka.
        {"entity_id": "912345678", "entity_type": "selskap",
         "entity_name": "Testlaks AS", "field": "antall_ansatte",
         "old_value": "10", "new_value": "12", "change_type": "endret",
         "source": "enhetsregisteret", "observed_at": "2026-09-21",
         "forrige_observed_at": "2026-09-14", "forrige_fetched_at": "",
         "published_at": "", "forrige_published_at": ""},
    ]
    felles = _felles_stubb(
        akva={"31397": {"navn": "OTERNESET", "prodomraade_kode": ""}},
        enhet={"912345678": {"navn": "Testlaks AS", "kommune": "BODØ"}},
        bevegelse=pl.DataFrame(rader))

    [uke] = nettsted.les_endringsuker(felles)

    assert uke["antall"] == 1, "én endring telles"
    assert uke["antall_egen_del"] == 1
    assert uke["utenfor_tellingen"] == 1
    assert uke["antall_rader"] == 3, "alle tre står i tabellene"
    assert uke["antall_med_egen_del"] == 2, "1 + 1, ikke 3"


def _akva_rad(felt, gammel, ny, change_type="endret", loknr="12235"):
    return {"entity_id": loknr, "entity_type": "lokalitet",
            "entity_name": f"LOK {loknr}", "field": felt,
            "old_value": gammel, "new_value": ny,
            "change_type": change_type, "source": "akvakultur",
            "observed_at": "2026-09-21",
            "forrige_observed_at": "2026-09-14", "forrige_fetched_at": "",
            "published_at": "", "forrige_published_at": ""}


def test_tallene_paa_ukesiden_teller_radene_som_staar_der():
    """Brikkene summerer til «Alle», og teksten til tabellen.

    Uke 41 (observert 05.10.2026): brikkene summerte til 158 under «Alle
    157», og «91 endringer» + «8 rader til» sto over en tabell med 98
    rader. Årsaken var én `tillatelser_trukket`-rad som
    `slaa_sammen_trukne()` slår inn i sin `tillatelser`-rad i tabellen,
    men som ble telt for seg i alt unntatt «Alle».

    Fiksturen har nettopp den formen: et par som slås sammen, et felt
    som kom (står i tabellen, telles ikke), og én selskapsdatarad.
    """
    rader = [
        # Paret: M-VN-0024 forsvant fordi den ble trukket. Én hendelse.
        _akva_rad("tillatelser", "M-VN-0024; M-VN-0027", "M-VN-0027"),
        _akva_rad("tillatelser_trukket", "M-VN-0001",
                  "M-VN-0001; M-VN-0024"),
        # En annen lokalitet, en vanlig endring.
        _akva_rad("kapasitet", "1", "2", loknr="31397"),
        # Et felt som kom: i tabellen, ikke i tellingen.
        _akva_rad("fylke", None, "TROMS",
                  change_type=nettsted.diff.FELT_NY, loknr="31397"),
        # Selskapsdata: står for seg.
        _enh_rad("antall_ansatte", "10", "12"),
    ]
    felles = _felles_stubb(
        akva={"12235": {"navn": "LOK 12235", "prodomraade_kode": ""},
              "31397": {"navn": "LOK 31397", "prodomraade_kode": ""}},
        enhet={"912345678": {"navn": "Testlaks AS", "kommune": "BODØ"}},
        bevegelse=pl.DataFrame(rader))

    [uke] = nettsted.les_endringsuker(felles)

    assert len(uke["hendelser"]) == 5, "fila har hver rad kilden ga"
    assert len(uke["ledet"]) == 3, "paret står som én rad"

    # Typebrikkene summerer til radene på siden. «Alle»-brikka er
    # overskriftstallet `antall`, ikke dette — se endringer-uke.html.j2.
    assert sum(k["antall"] for k in uke["typer"]) == uke["antall_rader"]
    assert uke["antall_rader"] == len(uke["ledet"]) + len(uke["egen_del"])

    # «N endringer» + «M rader til» er radene i hovedtabellen, og
    # «K endringer i selskapsdata» er radene i sin egen del.
    assert uke["antall"] + uke["utenfor_tellingen"] == len(uke["ledet"])
    assert uke["antall_egen_del"] == len(uke["egen_del"])
    assert uke["antall"] == 2, "paret er én hendelse, kapasiteten én"

    # Fila teller sine egne rader, ikke sidens.
    data = json.loads(nettsted._ukens_json(uke))
    assert sum(data["typer"].values()) == len(data["hendelser"]) == 5


# ------------------------------------------- et eierskifte som én rad
#
# R1c punkt 6 (03.12.2026). `diff.compare()` skriver én rad per felt, og
# et eierskifte er inntil fire: organisasjonsnummer, navn, type og form.
# MÅLT over de 15 ukene: 84 eierskapsrader er 43 (tillatelse, par), og uke
# 49 viste 42 rader om 11 tillatelser under «47 endringer». Siden viser
# én rad per tillatelse, med de andre feltene bak <details>. Filene har
# hver rad som før.

EIERSKIFTE = (("eier_orgnr", "911111111", "922222222"),
              ("eier_navn", "GAMMEL LAKS AS", "STOR LAKS ASA"),
              ("eier_type", "LimitedLiabilityCompany", "PublicLimitedCompany"),
              ("organisasjonsform", "AS", "ASA"))


def _eier_rad(felt, gammel, ny, nr="N-L-0031", change_type="endret",
              dato="2026-11-30", forrige="2026-11-23"):
    return {"entity_id": nr, "entity_type": "tillatelse", "entity_name": "",
            "field": felt, "old_value": gammel, "new_value": ny,
            "change_type": change_type, "source": "eierskap",
            "observed_at": dato, "forrige_observed_at": forrige,
            "forrige_fetched_at": "", "published_at": "",
            "forrige_published_at": ""}


def _eieruke(monkeypatch, rader):
    """Uke 49 med ett eierskifte på N-L-0031, slik `les_endringsuker()`
    skriver den. Alle de tre kildene bak faktasetningene er sammenlignet."""
    monkeypatch.setattr(nettsted, "sammenlignet_per_uke", lambda: {
        "2026-49": frozenset({"eierskap", "akvakultur", "biomasselag"})})
    felles = _felles_stubb(
        akva={"10978": {"navn": "NAUSTHOLMEN", "kommune": "LURØY",
                        "prodomraade_kode": ""}},
        eierskap={"N-L-0031": {"eier_orgnr": "922222222",
                               "eier_navn": "STOR LAKS ASA",
                               "eier_type": "PublicLimitedCompany",
                               "organisasjonsform": "ASA", "kapasitet": "900",
                               "kapasitet_enhet": "TN", "lokaliteter": "10978"},
                  "H-FS-0001": {"eier_orgnr": "933333333",
                                "eier_navn": "NYTT NAVN AS",
                                "eier_type": "LimitedLiabilityCompany",
                                "organisasjonsform": "AS"}},
        tillatelser_per_eier={"922222222": ["N-L-0031"],
                              "933333333": ["H-FS-0001"]},
        bevegelse=pl.DataFrame(rader))
    [uke] = nettsted.les_endringsuker(felles)
    return uke


def _setninger(fakta_uke) -> list[str]:
    return ["".join(x["tekst"] for x in s) for s in fakta_uke]


def test_et_eierskifte_er_en_rad_per_tillatelse_paa_ukesiden(monkeypatch):
    """«Eier: Gammel Laks AS → Stor Laks ASA», ikke fire rader. Nummeret,
    typen og formen for samme tillatelse samme dag står bak raden."""
    uke = _eieruke(monkeypatch, [_eier_rad(*f) for f in EIERSKIFTE] + [
        # Et selskap som skiftet navn: ett felt alene, og en egen rad.
        _eier_rad("eier_navn", "GAMMELT NAVN AS", "NYTT NAVN AS", nr="H-FS-0001"),
        # Kapasiteten på samme tillatelse: en annen type, en egen rad.
        _eier_rad("kapasitet", "780", "900")])

    assert [(h["type"], h["etikett"], h["fra"], h["til"]) for h in uke["ledet"]] == [
        ("eierskap", "Eier", "Gammelt Navn AS", "Nytt Navn AS"),
        ("eierskap", "Eier", "Gammel Laks AS", "Stor Laks ASA"),
        ("tillatelse", "Kapasitet", "780", "900")]
    navnebytte, samlet, _ = uke["ledet"]
    assert "detaljer" not in navnebytte, "ett felt alene har ingenting bak seg"
    assert samlet["detaljer_tittel"] == (
        "Organisasjonsnummer, eiertype og organisasjonsform")
    assert [(d["etikett"], d["fra"], d["til"]) for d in samlet["detaljer"]] == [
        ("Eiers organisasjonsnummer", "911111111", "922222222"),
        ("Eiertype", "aksjeselskap", "allmennaksjeselskap"),
        ("Organisasjonsform", "AS", "ASA")]


def test_tallene_paa_ukesiden_teller_eierskiftet_som_en_rad(monkeypatch):
    """Tellinger på siden teller det leseren ser: overskriften, «Alle»,
    typebrikkene og tabelltittelen. Uke 49 sa «47 endringer» og «Eierskap
    42» over det som nå er 16 og 11 rader."""
    uke = _eieruke(monkeypatch, [_eier_rad(*f) for f in EIERSKIFTE] + [
        _eier_rad("eier_navn", "GAMMELT NAVN AS", "NYTT NAVN AS", nr="H-FS-0001"),
        _eier_rad("kapasitet", "780", "900")])

    assert uke["antall"] == 3 == len(uke["ledet"])
    assert {k["id"]: k["antall"] for k in uke["typer"] if k["antall"]} == {
        "eierskap": 2, "tillatelse": 1}
    assert sum(k["antall"] for k in uke["typer"]) == uke["antall_rader"] == 3
    assert uke["antall"] + uke["utenfor_tellingen"] == len(uke["ledet"])


def test_filene_har_hver_eierrad_som_foer(monkeypatch):
    """Filene har alle radene. Sammenslåingen er sidens, og den samlede
    raden er en KOPI: ingen rad på vei til CSV, JSON og feed får noe
    hengt på seg, og hodet i filene teller som før."""
    uke = _eieruke(monkeypatch, [_eier_rad(*f) for f in EIERSKIFTE] + [
        _eier_rad("eier_navn", "GAMMELT NAVN AS", "NYTT NAVN AS", nr="H-FS-0001"),
        _eier_rad("kapasitet", "780", "900")])

    assert len(uke["hendelser"]) == 6 == uke["antall_i_fila"] == uke["antall_fil"]
    assert not any("detaljer" in h or "detaljer_tittel" in h
                   for h in uke["hendelser"])
    data = json.loads(nettsted._ukens_json(uke))
    assert data["antall"] == 6 == len(data["hendelser"])
    assert {k: n for k, n in data["typer"].items() if n} == {
        "eierskap": 5, "tillatelse": 1}
    assert sorted(h["felt"] for h in data["hendelser"]
                  if h["type"] == "eierskap") == [
        "eier_navn", "eier_navn", "eier_orgnr", "eier_type", "organisasjonsform"]
    assert "# 6 hendelser" in nettsted._ukens_csv(uke)


def test_ukesiden_nevner_eierskiftet_ved_navn_og_forsiden_teller(monkeypatch):
    """Sammendraget øverst på ukesiden: «Tillatelse N-L-0031 i Lurøy gikk
    fra … til …». Forsiden har antallet; flata «Denne uka i registrene»
    ved siden av nevner allerede det største skiftet ved navn."""
    uke = _eieruke(monkeypatch, [_eier_rad(*f) for f in EIERSKIFTE] + [
        _eier_rad("eier_navn", "GAMMELT NAVN AS", "NYTT NAVN AS", nr="H-FS-0001"),
        _eier_rad("kapasitet", "780", "900")])
    resten = ["Ingen lokaliteter endret status for fisk til stede.",
              "Kapasiteten endret seg på 1 tillatelse."]

    # ET NAVNEBYTTE ER IKKE ET EIERSKIFTE: én tillatelse, ikke to.
    assert uke["fakta"] == ["1 tillatelse fikk ny eier."] + resten
    assert _setninger(uke["fakta_uke"]) == [
        "Tillatelse N-L-0031 i Lurøy gikk fra Gammel Laks AS til Stor Laks ASA."
    ] + resten
    # NAVNENE ER FELTMERKET, så porten holder dem mot registrene. Den
    # forrige eieren har ingen tillatelser igjen, og ingen selskapsside.
    assert [(x["tekst"], x["url"], x["felt"])
            for x in uke["fakta_uke"][0] if x["felt"]] == [
        ("Gammel Laks AS", "", "eier_navn"),
        ("Stor Laks ASA", "/selskap/922222222/", "eier_navn")]


def _er(felt, nr="T-1", dato="2026-11-30", forrige="2026-11-23",
        slag="eierskap", **mer):
    etikett = {"eier_navn": "Eier", "eier_orgnr": "Eiers organisasjonsnummer",
               "eier_type": "Eiertype",
               "organisasjonsform": "Organisasjonsform"}.get(felt, felt)
    return {"kilde": "eierskap", "entity_id": nr, "dato": dato,
            "forrige_dato": forrige, "type": slag, "kildefelt": felt,
            "etikett": etikett, **mer}


def test_eierfelt_slaas_sammen_per_tillatelse_og_par():
    """Nøkkelen er (kilde, tillatelse, par). To uker der eieren først
    skiftet navn og tillatelsen så fikk en annen eier, er to ting som
    skjedde, og et felt som endret seg alene, er sin egen rad."""
    # ETT FELT ALENE: lista kommer urørt tilbake.
    alene = [_er("eier_navn"), _er("eier_navn", nr="T-2")]
    assert nettsted.slaa_sammen_eierfelt(alene) is alene

    # TO PAR for samme tillatelse: navnet 23.11, så eieren 30.11.
    rader = [_er("eier_navn", dato="2026-11-23", forrige="2026-11-16"),
             _er("eier_orgnr"), _er("eier_navn")]
    ut = nettsted.slaa_sammen_eierfelt(rader)
    assert [(r["dato"], r["kildefelt"], [d["kildefelt"] for d in r.get("detaljer", [])])
            for r in ut] == [("2026-11-23", "eier_navn", []),
                             ("2026-11-30", "eier_navn", ["eier_orgnr"])]
    assert ut[1]["detaljer_tittel"] == "Organisasjonsnummer"
    # RADENE SOM KOM INN, er ikke rørt.
    assert not any("detaljer" in r for r in rader)
    assert ut[1] is not rader[2] and ut[1]["detaljer"] == [rader[1]]


def test_den_samlede_eierraden_staar_der_den_foerste_sto():
    """Rekkefølgen i tabellen er sorteringens. Den samlede raden tar
    plassen til den første av dem, og ingen annen rad flytter seg."""
    annen = _er("kapasitet", nr="T-2", slag="tillatelse")
    foerst = _er("kapasitet", nr="T-0", slag="tillatelse")
    ut = nettsted.slaa_sammen_eierfelt(
        [foerst, _er("organisasjonsform"), annen, _er("eier_orgnr"), _er("eier_type")])
    assert [(r["entity_id"], r["kildefelt"]) for r in ut] == [
        ("T-0", "kapasitet"), ("T-1", "eier_orgnr"), ("T-2", "kapasitet")]
    # UTEN EN RAD OM NAVNET leder nummeret, og resten står i fast orden.
    assert [d["kildefelt"] for d in ut[1]["detaljer"]] == [
        "eier_type", "organisasjonsform"]
    assert ut[1]["detaljer_tittel"] == "Eiertype og organisasjonsform"


def test_bare_endringer_i_eierfelt_slaas_sammen():
    """Et eierfelt kilden begynte eller sluttet å oppgi, er en opplysning
    om rapporteringen, ikke om tillatelsen. Det står for seg og telles
    ikke. En rad uten tillatelse hører ikke sammen med noen."""
    kom = _er("eier_type", slag=nettsted.diff.FELT_NY)
    rader = [_er("eier_navn"), kom, _er("eier_orgnr")]
    ut = nettsted.slaa_sammen_eierfelt(rader)
    assert [(r["type"], r["kildefelt"]) for r in ut] == [
        ("eierskap", "eier_navn"), (nettsted.diff.FELT_NY, "eier_type")]
    assert [d["kildefelt"] for d in ut[0]["detaljer"]] == ["eier_orgnr"]
    assert ut[1] is kom

    uten = [_er("eier_navn", nr=""), _er("eier_orgnr", nr="")]
    assert nettsted.slaa_sammen_eierfelt(uten) == uten
    # EN ANNEN TYPE med et eierfelt er ikke et eierskifte: oppføringen kom.
    ny = [_er("eier_navn", slag="ny"), _er("eier_orgnr", slag="ny")]
    assert nettsted.slaa_sammen_eierfelt(ny) == ny


def test_den_samlede_eierraden_er_vesentlig_hvis_en_av_radene_er_det():
    """Som en samlet oppføring ellers. I dag er ingen eierrad teknisk
    (MÅLT 03.12.2026: 0 i de 15 ukene); regelen gjelder den dagen en
    kilde er «under avklaring»."""
    ves, tek = vesentlighet.VESENTLIG, vesentlighet.TEKNISK
    blandet = nettsted.slaa_sammen_eierfelt(
        [_er("eier_navn", klasse=tek), _er("eier_orgnr", klasse=ves)])
    assert [r["klasse"] for r in blandet] == [ves]
    teknisk = nettsted.slaa_sammen_eierfelt(
        [_er("eier_navn", klasse=tek), _er("eier_orgnr", klasse=tek)])
    assert [r["klasse"] for r in teknisk] == [tek]


def test_ukesiden_nevner_hoeyst_tre_eierskifter_og_teller_resten():
    """Tillatelsene som gikk fra samme eier til samme eier, er én setning.
    De tre største står ved navn; resten telles i én setning til slutt,
    sammen med skiftene som ikke kan stå med navn (personregelen).
    Setningene summerer til tillatelsene som fikk ny eier."""
    def skifte(i, numre, navn=True):
        return {"fra": f"9{i}", "til": f"8{i}", "numre": numre, "tonn": 0.0,
                "ledd": [nettsted._ledd(f"Skifte {i}.")] if navn else None}

    assert nettsted.EIERSETNINGER == 3
    fire = [skifte(1, ["A-1", "A-2"]), skifte(2, ["B-1"]), skifte(3, ["C-1"]),
            skifte(4, ["D-1", "D-2"])]
    alle = {"A-1", "A-2", "B-1", "C-1", "D-1", "D-2"}
    assert _setninger(nettsted.eiersetninger(fire, alle)) == [
        "Skifte 1.", "Skifte 2.", "Skifte 3.", "2 tillatelser til fikk ny eier."]
    # ALT ER NEVNT: ingen setning om resten.
    assert _setninger(nettsted.eiersetninger(fire[:2], {"A-1", "A-2", "B-1"})) == [
        "Skifte 1.", "Skifte 2."]
    # ET SKIFTE SOM IKKE KAN STÅ MED NAVN, telles.
    blandet = [skifte(1, ["A-1", "A-2"]), skifte(2, ["B-1"], navn=False)]
    assert _setninger(nettsted.eiersetninger(blandet, {"A-1", "A-2", "B-1"})) == [
        "Skifte 1.", "1 tillatelse til fikk ny eier."]
    # INGEN KAN STÅ MED NAVN: tom liste, og tellingen står alene som før.
    uten = [skifte(2, ["B-1"], navn=False)]
    assert nettsted.eiersetninger(uten, {"B-1"}) == []
    assert nettsted.eiersetninger([], set()) == []
    ledet = [{"type": "eierskap", "kildefelt": "eier_orgnr", "entity_id": "B-1",
              "til": ""}]
    assert _setninger(nettsted.ukefakta_med_navn(
        ledet, frozenset({"eierskap"}), uten)) == ["1 tillatelse fikk ny eier."]


def test_setningen_av_ledd_skrives_med_feltmerke_lenke_og_ubrutt_kode():
    """Ett sted, to maler: forsidens flate og ukesidens sammendrag. Et
    navn med selskapsside er en lenke, et uten er et <span>, og begge er
    feltmerket. Koden brytes ikke ved bindestreken."""
    ledd = [nettsted._ledd("Tillatelse "), nettsted._ledd("T-L-0002", kode=True),
            nettsted._ledd(" gikk fra "),
            nettsted._ledd("Fisk & Sønn AS", felt="eier_navn"), nettsted._ledd(" til "),
            nettsted._ledd("Stor Laks ASA", "/selskap/922222222/", "eier_navn"),
            nettsted._ledd(".")]
    html = nettsted._miljo().from_string(
        '{% from "ledd.html.j2" import leddsetning %}<li>{{ leddsetning(ledd) }}</li>'
    ).render(ledd=ledd)
    assert html == (
        '<li>Tillatelse <span class="ubrutt">T-L-0002</span> gikk fra '
        '<span data-felt="eier_navn">Fisk &amp; Sønn AS</span> til '
        '<a href="/selskap/922222222/" data-felt="eier_navn">Stor Laks ASA</a>.</li>')
    maler = Path(__file__).resolve().parents[1] / "maler"
    for navn in ("forside.html.j2", "endringer-uke.html.j2"):
        assert '{% from "ledd.html.j2" import leddsetning %}' in (
            maler / navn).read_text(encoding="utf-8"), navn


def test_ukesidens_mal_har_feltene_bak_raden_og_setningene_med_navn():
    """Malen granskes her; `test_et_eierskifte_er_en_rad_per_tillatelse`
    i test_ukas_tall måler det på hver bygget ukeside."""
    mal = (Path(__file__).resolve().parents[1] / "maler"
           / "endringer-uke.html.j2").read_text(encoding="utf-8")
    assert '<details class="radfelt">' in mal
    assert "<summary>{{ r.detaljer_tittel }}</summary>" in mal
    assert "{% for setning in u.fakta_uke %}" in mal
    assert "{{ leddsetning(setning) }}" in mal
    # FORSIDEN har antallet, ikke navnene.
    forside = (Path(__file__).resolve().parents[1] / "maler"
               / "forside.html.j2").read_text(encoding="utf-8")
    assert "f.uke_fakta" in forside and "fakta_uke" not in forside


def test_metabeskrivelsen_bruker_overskriftstallet():
    """Uke 41: «158 endringer» i søkeresultatet, «90» på siden."""
    uke = {"antall": 90, "antall_rader": 157, "vist": "uke 41, 2026",
           "spenn": "5.–11. oktober 2026",
           "hendelser": [{}] * 158}
    tillatelse = {"id": "tillatelse", "navn": "Tillatelse"}
    rader = [{}] * 47

    assert nettsted._ukens_overskriftstall(uke, None, rader) == 90
    assert nettsted._ukebeskrivelse(uke, None, rader).startswith(
        "90 endringer observert i uke 41, 2026")
    assert nettsted._ukens_overskriftstall(uke, tillatelse, rader) == 47
    assert nettsted._ukebeskrivelse(uke, tillatelse, rader).startswith(
        "47 av 157 rader i uke 41, 2026")


def test_ukesiden_klassifiserer_hver_rad_med_den_felles_regelen(monkeypatch):
    """45140 den 05.10.2026: en flytting på 24 m, versjonsdatoen, og at
    fisken var borte. Bare det siste er vesentlig.

    Regelen står i `vesentlighet`, og ukesiden skal bruke den — ikke en
    egen.
    """
    def lok(felt, fra, til, kilde="akvakultur", endring="endret"):
        return {"entity_id": "45140", "entity_type": "lokalitet",
                "entity_name": "NORDSKAFTET", "field": felt,
                "old_value": fra, "new_value": til, "change_type": endring,
                "source": kilde, "observed_at": "2026-09-21",
                "forrige_observed_at": "2026-09-14",
                "forrige_fetched_at": "", "published_at": "",
                "forrige_published_at": ""}
    rader = [lok("breddegrad", "66.629683", "66.629483"),
             lok("lengdegrad", "13.10985", "13.110067"),
             lok("versjon_gyldig_fra", "2024-07-15T22:00:00Z",
                 "2026-09-29T22:00:00Z"),
             lok("har_fisk", "Ja", "Nei", kilde="biomasselag")]
    monkeypatch.setattr(nettsted, "ukentlige_kilder",
                        lambda: frozenset({"akvakultur", "biomasselag"}))
    monkeypatch.setattr(vesentlighet, "avledede_felt", lambda: {})
    felles = _felles_stubb(
        akva={"45140": {"navn": "NORDSKAFTET", "prodomraade_kode": "8"}},
        po_navn={"8": "Helgeland til Bodø"},
        bevegelse=pl.DataFrame(rader))

    [uke] = nettsted.les_endringsuker(felles)

    klasse = {h["felt"]: h["klasse"] for h in uke["hendelser"]}
    assert klasse == {"breddegrad": "teknisk", "lengdegrad": "teknisk",
                      "versjon_gyldig_fra": "teknisk", "har_fisk": "vesentlig"}

    # OVERSKRIFTEN, BRIKKENE OG HOVEDTABELLEN teller de vesentlige.
    assert uke["antall"] == 1
    assert [h["felt"] for h in uke["ledet"]] == ["har_fisk"]
    assert uke["antall_rader"] == 1
    assert sum(k["antall"] for k in uke["typer"]) == uke["antall_rader"]
    # DE TEKNISKE står for seg, med eget antall.
    assert uke["tekniske"] == 3 == len(uke["tekniske_rader"])
    assert {h["felt"] for h in uke["tekniske_rader"]} == {
        "breddegrad", "lengdegrad", "versjon_gyldig_fra"}
    # FILENE er uendret: alle radene, og hodet teller som før.
    assert uke["antall_fil"] == 4
    data = json.loads(nettsted._ukens_json(uke))
    assert data["antall"] == 4
    assert len(data["hendelser"]) == 4
    assert sum(data["typer"].values()) == 4
    assert "# 4 hendelser" in nettsted._ukens_csv(uke)
    # Metabeskrivelsen følger overskriften.
    assert nettsted._ukebeskrivelse(uke, None, uke["ledet"]).startswith(
        "1 endring observert")


def test_artsbegrensningene_telles_av_radene_uten_grunn():
    """Uke 35: 118 lokaliteter, 76 mistet alle, 42 fikk sine første."""
    def h(eid, fra, til, dato="2026-08-24"):
        return {"kilde": "akvakultur", "kildefelt": "artsbegrensninger_antall",
                "entity_id": eid, "fra": fra, "til": til, "dato": dato}
    rader = [h("1", "1", "0"), h("2", "3", "0"), h("3", "0", "1"),
             h("4", "2", "1"),  # flyttet seg, men verken alt eller første
             {"kilde": "akvakultur", "kildefelt": "versjon_gyldig_fra",
              "entity_id": "5", "fra": "a", "til": "b", "dato": "2026-08-24"}]
    assert nettsted._artsbegrensninger(rader) == [{
        "dato": "2026-08-24", "lokaliteter": 4,
        "mistet_alle": 2, "fikk_forste": 1}]


def test_bare_uke_35_faar_setningen_om_artsbegrensningene(monkeypatch):
    def lok(dato, fra, til):
        return {"entity_id": "45119", "entity_type": "lokalitet",
                "entity_name": "ABELSNES II", "field": "artsbegrensninger_antall",
                "old_value": fra, "new_value": til, "change_type": "endret",
                "source": "akvakultur", "observed_at": dato,
                "forrige_observed_at": "", "forrige_fetched_at": "",
                "published_at": "", "forrige_published_at": ""}
    monkeypatch.setattr(nettsted, "ukentlige_kilder",
                        lambda: frozenset({"akvakultur"}))
    felles = _felles_stubb(
        akva={"45119": {"navn": "ABELSNES II", "prodomraade_kode": ""}},
        bevegelse=pl.DataFrame([lok("2026-08-24", "2", "0"),
                                lok("2026-09-14", "0", "1")]))
    uker = {u["slug"]: u for u in nettsted.les_endringsuker(felles)}
    assert uker["2026-35"]["artsbegrensninger"] == [{
        "dato": "2026-08-24", "lokaliteter": 1, "mistet_alle": 1,
        "fikk_forste": 0}]
    assert uker["2026-38"]["artsbegrensninger"] == []


def test_radtallet_kalles_rader_og_aldri_endringer():
    """Ett tall, ett ord. `antall_rader` er rader."""
    for navn in ("forside.html.j2", "endringer-uke.html.j2"):
        mal = (Path(__file__).resolve().parents[1] / "maler" / navn
               ).read_text(encoding="utf-8")
        for linje in mal.splitlines():
            if "antall_rader" in linje:
                assert "endring" not in linje, f"{navn}: {linje.strip()}"


def test_ukemerket_sier_naar_vi_saa_og_hva_vi_sammenlignet_mot():
    """«Observert i øyeblikksbildene 21.–27. september» var usant på to
    måter: vi observerte ÉN dag, og de seks andre har vi ikke sett på.

    Og «uka før» er ikke ett svar — kildene har ulikt etterslep, så uke
    39 sammenlignes mot både 14. og 15. september.
    """
    assert nettsted._ukemerke(["2026-09-21"], ["2026-09-14", "2026-09-15"]) \
        == "Observert 21. september 2026, endringer siden 14.–15. september"
    # Over et årsskifte står året på begge.
    assert nettsted._ukemerke(["2026-01-05"], ["2025-12-29"]) \
        == "Observert 5. januar 2026, endringer siden 29. desember 2025"
    # Uten forrige dato påstås ingen sammenligning.
    assert nettsted._ukemerke(["2026-09-21"], []) == "Observert 21. september 2026"


def test_aaret_fjernes_fra_hver_dato_og_ikke_fra_strengen():
    """Et `rsplit` på den ferdige strengen tok året av den SISTE datoen
    og lot det stå på de andre. Målt på uke 38: «siden 2. september
    2026, 7. september 2026 og 10. september»."""
    ut = nettsted._ukemerke(
        ["2026-09-14", "2026-09-15"],
        ["2026-09-02", "2026-09-07", "2026-09-10"])
    assert ut == ("Observert 14.–15. september 2026, endringer siden "
                  "2. september, 7. september og 10. september")


def test_tre_datoer_skrives_med_og_og_ikke_med_tankestrek():
    """En tankestrek mellom 14. og 20. ville påstått at vi observerte
    noe hver dag i mellom."""
    ut = nettsted._datoord(["2026-03-14", "2026-03-17", "2026-03-20"])
    assert "–" not in ut and " og " in ut


def test_borte_paastar_ikke_at_noe_forsvant_fra_registeret():
    """MÅLT 23.09.2026 mot Brønnøysunds åpne API: av de 29 selskapene
    uke 39 kalte «Ute av registeret», sto 20 der fortsatt og hadde
    byttet næringskode ut av søket vårt. Utvalget vårt ER et søk."""
    etiketter = {k["id"]: k["navn"] for k in nettsted.ENDRINGSTYPER}
    assert etiketter["borte"] == "Ute av vårt utvalg"
    assert etiketter["ny"] == "Ny i vårt utvalg"
    hva = {k["id"]: k["hva"] + " " + k.get("forbehold", "")
           for k in nettsted.ENDRINGSTYPER}
    assert "næringskode" in hva["borte"], (
        "forklaringen må si hvorfor en oppføring kan forsvinne uten å "
        "være slettet — ellers er etiketten bare vagere, ikke sannere")


# ================================== beleggsgrad tre: BESLUTNINGEN
#
# Trafikklyset avgjøres i to trinn — departementet fargelegger alle 13
# områdene, og så fastsettes forskrift for det som må reguleres. Et
# gult område krever ingen bestemmelse. Se `beslutning.py`.
#
# TESTENE HER LESER SYNTETISKE KROPPER. Påstandene om de ekte fem —
# 65 celler fylt, 46 av 46 enige med forskriftene, PO9 som eneste
# særskilt vurderte området i 2026 — er MÅLT og står i
# docs/VERIFISERING-PRESSEMELDINGER.md. Testsuiten kjører mot en tom
# engangsmappe (se tests/conftest.py), og en test som krever
# utviklerens datamappe er en test som er grønn fordi den ikke kjørte.

def _kropp(tekst: str) -> bytes:
    return f"""<!DOCTYPE html><html><head>
<meta property="og:url" content="https://www.regjeringen.no/x/id1/">
</head><body><p>{tekst}</p></body></html>""".encode("utf-8")


def _legg_kropp(monkeypatch, tmp_path, runde, dato, tekst):
    """Skriver en kropp og pinner summen, som for de ekte fem."""
    import gzip
    import hashlib

    kat = tmp_path / "pm"
    kat.mkdir(exist_ok=True)
    rå = _kropp(tekst)
    (kat / f"{dato}.bin.gz").write_bytes(gzip.compress(rå))
    monkeypatch.setattr(beslutning, "ARKIV", kat)
    monkeypatch.setitem(beslutning.KROPPER, runde,
                        (dato, hashlib.sha256(rå).hexdigest()))
    beslutning.hent.cache_clear()
    beslutning._kropp.cache_clear()
    beslutning.saerskilt.cache_clear()


# Ordrett fra den arkiverte 2017-kroppen, sha256 896b9570…  Den er
# hele grunnen til at parseren er posisjonsbasert.
SETNING_2017 = (
    "Regjeringen har besluttet at 8 produksjonsområder settes til grønt "
    "(produksjonsområdene 1 og 7-13), tre produksjonsområder settes til "
    "gult (2, 5 og 6) og to produksjonsområder settes til rødt (3 og 4)."
)


def test_tre_farger_i_en_setning_fordeles_riktig(monkeypatch, tmp_path):
    """Regresjonen som ble målt 23.09.2026: et avsnittsvis oppslag ga
    PO 2, 3, 4, 5 og 6 fargen GRØNN, der de er gul, rød, rød, gul, gul.
    Hver parentes hører til fargeordet FORAN seg."""
    _legg_kropp(monkeypatch, tmp_path, "2018", "2017-10-30", SETNING_2017)

    d = beslutning.hent("2018")

    assert {po: d[po]["farge"] for po in sorted(d, key=int)} == {
        "1": "gronn", "2": "gul", "3": "rod", "4": "rod", "5": "gul",
        "6": "gul", "7": "gronn", "8": "gronn", "9": "gronn",
        "10": "gronn", "11": "gronn", "12": "gronn", "13": "gronn"}


def test_en_endret_kropp_stopper_lesingen(monkeypatch, tmp_path):
    """Summen er pinnet av samme grunn som fontene er det: en kropp som
    har endret seg skal stoppe, ikke leses stille."""
    _legg_kropp(monkeypatch, tmp_path, "2018", "2017-10-30", SETNING_2017)
    monkeypatch.setitem(beslutning.KROPPER, "2018", ("2017-10-30", "00" * 32))
    beslutning.hent.cache_clear()
    beslutning._kropp.cache_clear()

    with pytest.raises(beslutning.Kroppsprik):
        beslutning.hent("2018")


def test_aarstall_i_parentes_er_ikke_et_produksjonsomraade():
    """«Meld. St. 16 (2014-2015)» står i et avsnitt i hver eneste av de
    fem meldingene. Et produksjonsområde har nummer 1-13."""
    assert beslutning._numre("2014-2015") == []
    assert beslutning._numre("PO4") == ["4"]
    assert beslutning._numre("produksjonsområdene 1 og 7-13") == [
        "7", "8", "9", "10", "11", "12", "13", "1"]


def test_sammendrag_uten_numre_fyller_ingen_celle(monkeypatch, tmp_path):
    """«Ni områder får gult lys» er et sammendrag, ikke en oppregning.
    En celle fylles av tall, aldri av en telling."""
    _legg_kropp(monkeypatch, tmp_path, "2018", "2017-10-30",
                "Ni områder får gult lys. Ett område får rødt lys.")

    assert beslutning.hent("2018") == {}


def test_saerskilt_leses_ordrett_og_bare_der_omraadet_navngis(
        monkeypatch, tmp_path):
    """Punktet i oppdraget: kort, med kilde, uten tolkning. Avsnittet
    som bare NEVNER regelen, uten å navngi et område, fyller ingenting."""
    _legg_kropp(
        monkeypatch, tmp_path, "2026", "2026-06-19",
        "Ved årets fargelegging gjelder dette ett av produksjonsområdene, "
        "Vestfjorden og Vesterålen (PO9). I tråd med Trafikklysmeldingen, "
        "Meld. St. 16 (2014-2015), har departementet gjort en særskilt "
        "vurdering av miljøtilstanden i PO9.")

    d = beslutning.saerskilt("2026")

    assert list(d) == ["9"]
    assert "særskilt vurdering av miljøtilstanden i PO9" in d["9"]["sitat"]
    assert d["9"]["dato"] == "2026-06-19"


def test_alle_fem_fargeleggingsrundene_er_lest_og_godkjent():
    """Heine leste avsnittene i docs/VERIFISERING-FARGELEGGINGEN.md mot
    sidene på regjeringen.no 23.09.2026, og alle stemmer ordrett.

    Lista blir stående som en LISTE og ikke «alle»: kommer det en
    2028-runde, skal den leses før den vises."""
    # Konstantene, ikke parsingen: testsuiten kjører mot en tom
    # engangsmappe (tests/conftest.py), så arkivkroppene finnes ikke
    # her. At de fem faktisk parser til 65 celler er MÅLT og står i
    # docs/VERIFISERING-FARGELEGGINGEN.md.
    assert beslutning.GODKJENT == set(beslutning.KROPPER)


def test_den_saerskilte_vurderingen_har_sin_EGEN_kvittering():
    """Avsnittene for 2018 og 2020 ble funnet etter at fargeleggingen
    var lest, og er ikke godkjent ennå. At de ligner er ikke nok."""
    assert beslutning.SAERSKILT_GODKJENT == frozenset(
        {"2022", "2024", "2026"})
    assert {"2018", "2020"} <= set(beslutning.KROPPER), (
        "de to er PARSET — de skal bare ikke vises")
    assert not (beslutning.SAERSKILT_GODKJENT & {"2018", "2020"})


def test_beslutning_er_en_egen_beleggsgrad():
    """Tre grader, og de sier hver sin ting om HVOR fargen står."""
    assert set(nettsted.LESEMAATE) >= {"ordrett", "kapittelhjemmel",
                                       "beslutning"}
    assert "kunngjøring" in nettsted.LESEMAATE["beslutning"]
    assert "forskriften" in nettsted.LESEMAATE["ordrett"]


# ================================ selskapsdata står for seg
#
# MÅLT uke 39: 402 av 440 telte endringer var ett slag, og 369 av dem
# var `antall_ansatte`. Et tall der 91 % er løpende registervedlikehold
# svarer ikke på spørsmålet forsiden stiller.

def _enh_rad(felt, gammel, ny, eid="912345678"):
    return {"entity_id": eid, "entity_type": "selskap",
            "entity_name": "Testlaks AS", "field": felt,
            "old_value": gammel, "new_value": ny, "change_type": "endret",
            "source": "enhetsregisteret", "observed_at": "2026-09-21",
            "forrige_observed_at": "2026-09-14", "forrige_fetched_at": "",
            "published_at": "", "forrige_published_at": ""}


def test_selskapsdata_telles_ikke_i_overskriftstallet():
    felles = _felles_stubb(
        akva={"1": {"navn": "A", "prodomraade_kode": "4"}},
        po_navn={"4": "Nordhordland til Stadt"},
        enhet={"912345678": {"navn": "Testlaks AS", "kommune": "BODØ"}},
        bevegelse=pl.DataFrame([
            _enh_rad("antall_ansatte", "12", "13"),
            _enh_rad("poststed", "BODØ", "TROMSØ"),
            _po_rad("1", "ROD", "GUL"),
        ]))

    [uke] = nettsted.les_endringsuker(felles)

    assert uke["antall_rader"] == 3
    assert uke["antall"] == 1, "bare trafikklysvedtaket telles"
    assert uke["antall_egen_del"] == 2
    assert [h["type"] for h in uke["ledet"]] == ["trafikklys"]
    assert {h["type"] for h in uke["egen_del"]} == {"selskap"}


def test_tallet_sier_hva_det_teller():
    """«38 endringer» alene lar leseren tro det er alt som skjedde.
    Setningen navngir slagene, og den bygges av slagene som FAKTISK er
    der — en fast setning ville stått og løyet den uka et slag mangler."""
    felles = _felles_stubb(
        akva={"1": {"navn": "A", "prodomraade_kode": "4"}},
        po_navn={"4": "Nordhordland til Stadt"},
        enhet={"912345678": {"navn": "Testlaks AS", "kommune": "BODØ"}},
        bevegelse=pl.DataFrame([_enh_rad("antall_ansatte", "12", "13"),
                                _po_rad("1", "ROD", "GUL")]))

    [uke] = nettsted.les_endringsuker(felles)

    assert uke["ledet_slag"] == "trafikklys"
    setninger = nettsted._sammendrag(uke)
    tekst = " ".join(s["tekst"] for s in setninger)
    # UKA STÅR I OVERSKRIFTEN, ikke i setningen, og én endring er «1
    # endring» (R1c, 03.12.2026; til da «1 endringer observert i uke 39,
    # 2026.»).
    assert setninger[0]["tekst"] == "1 endring observert.\nTrafikklys."
    assert "uke 39" not in tekst
    # SETNINGEN OM SELSKAPSDATA ER UTE fra R1c. Ukessiden sier det selv
    # over sin egen del, og forsiden peker dit med én lenke.
    assert "selskapsdata" not in tekst
    assert all(set(s) == {"tekst"} for s in setninger)



def test_forsiden_sier_hvilket_slag_som_hadde_flest_endringer():
    """«Flest endringer gjaldt tillatelser (47): …», ikke «Størst er
    tillatelse med 47: …». Tallet er det samme som før."""
    uke = {"antall": 75, "vist": "uke 41, 2026", "antall_egen_del": 0,
           "ledet_slag": "tillatelser og lokalitetsopplysninger",
           "typer": [dict(k, antall={"tillatelse": 47, "lokalitet": 28}
                          .get(k["id"], 0))
                     for k in nettsted.ENDRINGSTYPER]}
    tekster = [s["tekst"] for s in nettsted._sammendrag(uke)]
    assert ("Flest endringer gjaldt tillatelser (47): kapasitet, formål "
            "eller hvilke lokaliteter de hører til.") in tekster
    assert not any("Størst er" in t for t in tekster)
    # Et slag uten egen forklaring bruker `hva`.
    uke["typer"] = [dict(k, antall={"lokalitet": 28}.get(k["id"], 0))
                    for k in nettsted.ENDRINGSTYPER]
    assert ("Flest endringer gjaldt lokalitetsopplysninger (28): navn, "
            "kommune, arter, kapasitet eller posisjon.") in [
        s["tekst"] for s in nettsted._sammendrag(uke)]

def test_selskapsdatadelen_er_apen_uten_javascript():
    """`<details open>` som skriptet LUKKER, ikke en skjult del som
    skriptet åpner. En del som må åpnes av et skript er en del som ikke
    finnes for den som har skript av."""
    mal = (Path(__file__).resolve().parents[1]
           / "maler" / "endringer-uke.html.j2").read_text(encoding="utf-8")
    assert 'details class="egen-del" open data-lukk-ved-js' in mal

    js = (Path(__file__).resolve().parents[1]
          / "maler" / "kystloggen.js").read_text(encoding="utf-8")
    assert "details[data-lukk-ved-js]" in js
    assert "d.open = false" in js


def test_selskapsdata_heter_selskapsdata():
    etiketter = {k["id"]: k["navn"] for k in nettsted.ENDRINGSTYPER}
    assert etiketter["selskap"] == "Selskapsdata"
    assert nettsted.EGEN_DEL == frozenset({"selskap"})
    assert nettsted.TELLER["selskap"] is False


# ============================================ verten: Cloudflare Pages

def test_vertsnavnet_staar_ett_sted():
    """MÅLT 23.09.2026 sto `https://kystloggen.no` som bokstav fire
    steder UTENOM `BASEURL`: tre `siter.url` og én permalenke i en mal.
    En forhåndsvisning på pages.dev ville fortalt leseren at den var
    originalen, og bedt henne sitere en adresse som ikke serverte
    innholdet."""
    from pathlib import Path

    rot = Path(__file__).resolve().parents[1]
    kode = (rot / "nettsted.py").read_text(encoding="utf-8")
    # Konstanten selv, og kommentarene som forklarer den, er unntatt.
    linjer = [ln for ln in kode.splitlines()
              if "kystloggen.no" in ln
              and not ln.lstrip().startswith("#")
              and "BASEURL = " not in ln]
    assert linjer == [], "hardkodet vertsnavn:\n  " + "\n  ".join(linjer)

    for mal in sorted((rot / "maler").glob("*.j2")):
        tekst = mal.read_text(encoding="utf-8")
        # Kommentarblokker i malene ({# … #}) er prosa.
        uten_prosa = re.sub(r"(?s)\{#.*?#\}", "", tekst)
        assert "kystloggen.no" not in uten_prosa, mal.name


def test_kanonisk_url_regnes_av_filstien():
    from pathlib import Path

    rot = Path("/ut")
    assert nettsted.sidesti(rot / "index.html", rot) == "/"
    assert nettsted.sidesti(rot / "lokalitet" / "31397" / "index.html",
                            rot) == "/lokalitet/31397/"
    assert nettsted.sidesti(rot / "endringer" / "feed.xml",
                            rot) == "/endringer/feed.xml"


def test_uten_vertsnavn_blir_kanonisk_en_relativ_sti(monkeypatch):
    """Tom `HAVBRUK_BASEURL` betyr «vi vet ikke hvor dette skal ligge»,
    og da er en relativ sti det sanne svaret — ikke et påfunnet domene.
    Malen utelater da `<link rel=canonical>` helt."""
    from pathlib import Path

    monkeypatch.setenv("HAVBRUK_BASEURL", "")
    rot = Path("/ut")
    assert nettsted.kanonisk_url(rot / "om" / "index.html", rot) == "/om/"


def test_robots_tillater_alle_roboter_ogsaa_ai(tmp_path):
    tekst = nettsted.skriv_robots(tmp_path).read_text(encoding="utf-8")

    assert "User-agent: *" in tekst and "Allow: /" in tekst
    assert "Disallow:" not in tekst, "ingen skal stenges ute"
    assert f"Sitemap: {nettsted.BASEURL}/sitemap.xml" in tekst

    # AI-søk, AI-agent og AI-trening, hver for seg.
    for robot in ("OAI-SearchBot", "GPTBot", "ChatGPT-User", "ClaudeBot",
                  "Claude-User", "Google-Extended", "PerplexityBot",
                  "CCBot", "Applebot-Extended", "Bytespider"):
        assert f"User-agent: {robot}" in tekst, robot


def test_robots_sier_at_den_er_eneste_kilde():
    """To steder som kan si ulike ting om hvem som slipper inn, er
    formen F6 og F7 hadde — og her ville det ene stedet vært en
    innstilling i et kontrollpanel ingen leser i koden."""
    import inspect

    kilde = inspect.getsource(nettsted.skriv_robots)
    assert "Bot Preference Sync" in kilde


def test_redirects_sender_www_til_uten_www(tmp_path):
    nettsted.skriv_vertsfiler(tmp_path)
    tekst = (tmp_path / "_redirects").read_text(encoding="utf-8")

    assert ("https://www.kystloggen.no/* https://kystloggen.no/:splat 301"
            in tekst)


def test_headers_er_strenge_fordi_siden_er_enkel(tmp_path):
    """MÅLT: null eksterne forespørsler. Da er `'self'` ikke en
    innstramming som koster noe — det er en beskrivelse av det som
    allerede er sant, håndhevet."""
    tekst = nettsted.skriv_vertsfiler(tmp_path).read_text(encoding="utf-8")

    assert "default-src 'self'" in tekst
    assert "frame-ancestors 'none'" in tekst
    assert "object-src 'none'" in tekst
    # Skript har INGEN inline-åpning. `wasm-unsafe-eval` er Pagefind.
    assert "script-src 'self' 'wasm-unsafe-eval'" in tekst
    assert "script-src 'self' 'unsafe-inline'" not in tekst

    assert "X-Content-Type-Options: nosniff" in tekst
    assert "Referrer-Policy: strict-origin-when-cross-origin" in tekst

    # Tegnsett på det verten ellers gjetter feil på. 2 277 feeder og
    # 1 787 CSV-er, og nesten hvert norsk stedsnavn har en æøå.
    assert "Content-Type: application/atom+xml; charset=utf-8" in tekst
    assert "Content-Type: text/csv; charset=utf-8" in tekst

    assert "max-age=31536000, immutable" in tekst



def test_hver_kilde_i_jsonld_har_beskrivelse_lisens_og_rad_paa_om():
    """Hver kilde en side kan bygge på, får et fullt Dataset. Og `url`-
    ankeret finnes: /om/ har en rad per kilde i `LISENSRAD`."""
    alle = set(nettsted.SIDENS_KILDER) | set(nettsted.ENDRINGSKILDER) | \
        set(nettsted.FORSIDEKILDER) | set(nettsted.SELSKAPSKILDER) | \
        set(nettsted.PO_KILDER) | set(nettsted.ANALYSE_KILDER)
    for kilde in sorted(alle):
        node = nettsted.kildenode(kilde, nettsted.kildevilkaar())
        assert len(node["description"]) >= 50, kilde
        lisenser = node["license"] if isinstance(node["license"], list) \
            else [node["license"]]
        assert lisenser and all(l.startswith("https://") for l in lisenser), kilde
        assert node["url"].endswith(f"/om/#kilde-{kilde}"), kilde
        assert kilde in nettsted.LISENSRAD, kilde
        assert node["creator"]["@type"] == "Organization", kilde
        assert node["creator"]["name"], kilde


def test_kildenodens_creator_er_utgiveren_og_gjettes_ikke(monkeypatch):
    """`creator` er `UTGIVER[kilde]`. Trafikklysvedtak er unntaket Heine
    bestemte 19.10.2026: departementet er `creator`, kilden står utenfor
    `UTGIVER`, og `provider` er som før — ingen. En kilde uten utgiver
    kaster i stedet for å få en."""
    vilkaar = nettsted.kildevilkaar()
    assert nettsted.kildenode("biomasselag", vilkaar)["creator"]["name"] \
        == "Fiskeridirektoratet"
    assert nettsted.kildenode("unntaksvekst", vilkaar)["creator"]["name"] \
        == "Mattilsynet"

    trafikklys = nettsted.kildenode("trafikklysvedtak", vilkaar)
    assert "trafikklysvedtak" not in nettsted.UTGIVER
    assert trafikklys["creator"]["name"] == "Nærings- og fiskeridepartementet"
    assert "provider" not in trafikklys

    utgiver = dict(nettsted.UTGIVER)
    del utgiver["lusetall"]
    monkeypatch.setattr(nettsted, "UTGIVER", utgiver)
    with pytest.raises(nettsted.UbelagtKilde, match="lusetall"):
        nettsted.kildenode("lusetall", vilkaar)


def test_porten_krever_creator_paa_hvert_dataset(tmp_path):
    """Også i `isBasedOn`. En `creator` uten `name` teller ikke."""
    import publiseringsvakt

    def side(topp: dict, kilde: dict) -> str:
        felles = {"@type": "Dataset", "description": "d" * 50,
                  "license": "https://x/", "url": "https://x/"}
        data = {**felles, "name": "topp", **topp,
                "isBasedOn": [{**felles, "name": "kilde", **kilde}]}
        return ('<script type="application/ld+json">'
                + json.dumps(data) + "</script>")

    skaper = {"creator": {"@type": "Organization", "name": "Kystloggen"}}
    (tmp_path / "hel.html").write_text(side(skaper, skaper), encoding="utf-8")
    assert publiseringsvakt.jsonldfunn(tmp_path) == []

    (tmp_path / "topp.html").write_text(side({}, skaper), encoding="utf-8")
    (tmp_path / "kilde.html").write_text(side(skaper, {}), encoding="utf-8")
    (tmp_path / "uten_navn.html").write_text(
        side(skaper, {"creator": {"@type": "Organization"}}),
        encoding="utf-8")
    funn = {f.fil: f for f in publiseringsvakt.jsonldfunn(tmp_path)}
    assert set(funn) == {"topp.html", "kilde.html", "uten_navn.html"}
    assert "topp mangler creator med name" in funn["topp.html"].utdrag
    assert "kilde mangler creator med name" in funn["kilde.html"].utdrag
    assert "creator med name" in funn["uten_navn.html"].utdrag


def test_toppnivaaets_creator_er_kystloggen_med_url(monkeypatch):
    """Forsiden sa «Person» fram til 19.10.2026; de andre sa
    «Organization» uten adresse. Nå er alle like."""
    monkeypatch.setenv("HAVBRUK_BASEURL", "https://kystloggen.no")
    assert nettsted.kystloggen() == {"@type": "Organization",
                                     "name": "Kystloggen",
                                     "url": "https://kystloggen.no/"}
    d = _jsonld_av(_side())
    assert d["creator"] == nettsted.kystloggen()


def test_porten_feller_dataset_uten_lisens_url_eller_beskrivelse(tmp_path):
    """Porten parser JSON-LD fra hver side i bygget. Lokalitetssiden
    består, med nedlastingene på plass; den gamle kildenoden og en
    manglende fil faller."""
    import publiseringsvakt
    html = _side()
    d = _jsonld_av(html)
    side = tmp_path / "lokalitet" / "31397" / "index.html"
    side.parent.mkdir(parents=True)
    side.write_text(html, encoding="utf-8")
    for dl in d["distribution"]:
        (side.parent / dl["contentUrl"]).write_bytes(b"x")
    assert publiseringsvakt.jsonldfunn(tmp_path) == []

    (side.parent / d["distribution"][0]["contentUrl"]).unlink()
    funn = publiseringsvakt.jsonldfunn(tmp_path)
    assert [f.slag for f in funn] == ["jsonld"]
    assert "finnes ikke" in funn[0].utdrag

    gammel = ('<script type="application/ld+json">{"@type": "Dataset", '
              '"name": "x", "isBasedOn": [{"@type": "Dataset", '
              '"name": "akvakultur"}]}</script>')
    (tmp_path / "gammel.html").write_text(gammel, encoding="utf-8")
    gammel_funn = [f for f in publiseringsvakt.jsonldfunn(tmp_path)
                   if f.fil == "gammel.html"]
    assert gammel_funn[0].antall == 2

def test_hver_xml_fil_treffes_av_noeyaktig_en_content_type(tmp_path):
    """`/*.xml` traff også `/sitemap.xml`, som ble servert som Atom til
    12.10.2026. Cloudflare slår sammen regler, så en ekstra regel ville
    gitt to Content-Type. Stiene er `skriv_feeder()`s fire former."""
    import publiseringsvakt
    nettsted.skriv_vertsfiler(tmp_path)
    for rel in ("sitemap.xml", "endringer/feed.xml",
                "lokalitet/31397/feed.xml", "produksjonsomrade/3/feed.xml",
                "selskap/912345678/feed.xml"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("<x/>", encoding="utf-8")
    assert publiseringsvakt.innholdstypefunn(tmp_path) == []
    regler = dict(publiseringsvakt._hoderegler(
        (tmp_path / "_headers").read_text(encoding="utf-8")))
    assert regler["/sitemap.xml"]["content-type"] == \
        "application/xml; charset=utf-8"
    assert regler["/selskap/*/feed.xml"]["content-type"] == \
        "application/atom+xml; charset=utf-8"

    # Og prøven ser feilen: en ny .xml uten regel, og den gamle regelen.
    (tmp_path / "ukjent.xml").write_text("<x/>", encoding="utf-8")
    assert [f.fil for f in publiseringsvakt.innholdstypefunn(tmp_path)] \
        == ["ukjent.xml"]
    (tmp_path / "ukjent.xml").unlink()
    with open(tmp_path / "_headers", "a", encoding="utf-8") as f:
        f.write("\n/*.xml\n  Content-Type: application/atom+xml\n")
    assert len(publiseringsvakt.innholdstypefunn(tmp_path)) == 5

def test_404_gjetter_ikke(tmp_path):
    """Et lokalitetsnummer som ikke finnes kan være nedlagt,
    feilskrevet eller utenfor utvalget vårt — og de tre betyr helt
    forskjellige ting."""
    mal = (Path(__file__).resolve().parents[1]
           / "maler" / "404.html.j2").read_text(encoding="utf-8")
    assert "nedlagt før 2026, feilskrevet eller utenfor utvalget vårt" in \
        " ".join(mal.split())
    assert 'href="/lokalitet/"' in mal and 'href="/sok/"' in mal


def test_sterkeste_belegg_vises_og_de_andre_listes():
    """Rekkefølgen er hvor DIREKTE fargeordet står: ordrett i
    forskriften, så ordrett i kunngjøringen, så utledet av kapittel.
    De to første er begge ordrett; den tredje er en slutning."""
    assert nettsted.BELEGGSRANG[:2] == ("ordrett", "beslutning")
    assert nettsted.BELEGGSRANG.index("kapittelhjemmel") > (
        nettsted.BELEGGSRANG.index("beslutning"))


def test_en_uenighet_mellom_kildene_gjemmes_ikke_bak_rangeringen():
    """MÅLT 23.09.2026 finnes ingen — 46 av 46 overlappende celler er
    enige. Regelen står likevel, fordi en framtidig uenighet ellers
    ville sett ut som enda en bekreftelse."""
    mal = (Path(__file__).resolve().parents[1]
           / "maler" / "produksjonsomrade.html.j2").read_text(encoding="utf-8")
    assert "runde-ellers--uenig" in mal
    assert "{% if e.enig %}også{% else %}men{% endif %}" in mal


# ================================================== publiser.py

def test_publiser_krever_ordet_ja():
    """Ikke «y», ikke enter, ikke «ja» med stor J som feiler stille. Et
    spørsmål som kan besvares ved et uhell er ikke et spørsmål."""
    kode = (Path(__file__).resolve().parents[1]
            / "publiser.py").read_text(encoding="utf-8")
    assert 'if svar != "ja":' in kode


def test_publiser_har_ingen_vei_rundt_porten():
    """`--uten-bygg` hopper over byggingen. Den skal ikke kunne hoppe
    over porten: et flagg som slo den av ville stått i vanen om et
    halvt år."""
    kode = (Path(__file__).resolve().parents[1]
            / "publiser.py").read_text(encoding="utf-8")
    assert "publiseringsvakt.ukvittert(funn)" in kode

    # `--uten-vakt` sendes til BYGGET, fordi porten kjøres for seg i
    # steg 3 og ikke skal kjøres to ganger. Den er ikke et flagg på
    # `publiser.py`.
    import argparse
    import ast

    tre = ast.parse(kode)
    flagg = {a.value for n in ast.walk(tre)
             if isinstance(n, ast.Call)
             and isinstance(n.func, ast.Attribute)
             and n.func.attr == "add_argument"
             for a in n.args if isinstance(a, ast.Constant)}
    assert flagg == {"--produksjon", "--uten-bygg"}, flagg
    del argparse


def test_publiser_krever_at_begge_repoene_er_rene_og_pushet():
    kode = (Path(__file__).resolve().parents[1]
            / "publiser.py").read_text(encoding="utf-8")
    assert 'krev_sporbar(ROT, "koderepoet")' in kode
    assert 'krev_sporbar(DATAREPO, "datarepoet")' in kode
    assert '"log", "origin/main..HEAD"' in kode


def test_publiser_gaar_til_forhandsvisning_uten_flagg():
    """Produksjon er et VALG, ikke en standard."""
    kode = (Path(__file__).resolve().parents[1]
            / "publiser.py").read_text(encoding="utf-8")
    assert ("gren = PRODUKSJONSGREN if args.produksjon else FORHANDSGREN"
            in kode)


def test_publiser_ber_aldri_om_en_nokkel():
    """wrangler autentiserer i nettleseren. Skriptet skal ikke lese,
    skrive eller be om noe hemmelig."""
    kode = (Path(__file__).resolve().parents[1]
            / "publiser.py").read_text(encoding="utf-8")
    for ord_ in ("CLOUDFLARE_API_TOKEN", "getpass", "api_token",
                 "--api-key", "CF_API"):
        assert ord_ not in kode, ord_


def test_forhandsvisning_er_aldri_produksjonsgrenen():
    """Den ene feilen `publiser.py` ikke kan oppdage i ettertid."""
    import publiser

    assert publiser.FORHANDSGREN != publiser.PRODUKSJONSGREN
    assert publiser.PRODUKSJONSGREN == "main"


def test_grenen_oppgis_alltid_ogsaa_for_produksjon():
    """Fram til 23.09.2026 lot `--produksjon` wrangler utlede grenen av
    git. Det virker helt til noen publiserer fra en annen gren, og da
    går utrullingen til en forhåndsvisning UTEN at noe sier fra."""
    kode = (Path(__file__).resolve().parents[1]
            / "publiser.py").read_text(encoding="utf-8")
    assert '"--project-name", PROSJEKT, "--branch", gren]' in kode
    assert "if not args.produksjon:\n        wrangler +=" not in kode


# ---- lusegrafen plasserer søylene etter DATO (08.10.2026) -------------
#
# Fram til 08.10.2026 sto rad nummer i på plass i, og en uke lokaliteten
# ikke står i hos kilden ble trykket bort fra tidsaksen. Formene under er
# de EKTE hullene, målt i datarepoet 08.10.2026 over 767 ukesnapshots
# (2012-01-02 til 2026-09-07):
#
#   20797 URDVIKA   3 uker borte, 2018-11-26 til 2018-12-10
#   12020           243 uker borte, 2013-05-27 til 2018-01-15
#
# Ingen av de to har et eneste lusetall, så sidene deres har ingen graf.
# Verdiene her er lagt inn for at det skal FINNES en graf å måle; det
# som prøves er plasseringen, og den er de ekte datoene.

_FORSTE, _SISTE = dt.date(2012, 1, 2), dt.date(2026, 9, 7)


def _serie_med_hull(fra: str, til: str, verdi="0.1", brakk=()):
    """Alle mandager 2012-01-02–2026-09-07 unntatt [fra, til]."""
    ut, d = [], _FORSTE
    a, b = dt.date.fromisoformat(fra), dt.date.fromisoformat(til)
    while d <= _SISTE:
        if not a <= d <= b:
            aar, uke, _ = d.isocalendar()
            ut.append({"dato": d.isoformat(), "iso_aar": str(aar),
                       "iso_uke": f"{uke:02d}", "voksne_hunnlus": verdi,
                       "brakklagt": "True" if d.isoformat() in brakk
                       else "False"})
        d += dt.timedelta(weeks=1)
    return ut


@pytest.mark.parametrize("fra,til,borte", [
    ("2018-11-26", "2018-12-10", 3),       # 20797
    ("2013-05-27", "2018-01-15", 243),     # 12020 (og 12023)
])
def test_hullet_er_et_tomrom_like_bredt_som_ukene_det_dekker(fra, til, borte):
    serie = _serie_med_hull(fra, til)
    assert len(serie) == 767 - borte, "formen er den målte"
    g = nettsted.lusegraf(serie)
    assert g["ukeplasser"] == 767
    assert g["mangler"] == borte
    assert g["uker"] == len(serie), "radene telles som før"

    steg = g["plott_bredde"] / 767
    xs = [s["x"] for s in g["soyler"]]
    # Søylen før hullet og søylen etter står (borte + 1) uker fra
    # hverandre — ikke én, som da radnummeret var plassen.
    i = next(k for k, u in enumerate(serie) if u["dato"] > til)
    assert xs[i] - xs[i - 1] == pytest.approx((borte + 1) * steg, abs=0.15)
    # Og den siste søylen står på den siste uka, ikke `borte` uker for
    # tidlig.
    assert xs[-1] == pytest.approx(g["plott_x"] + 766 * steg, abs=0.1)


def test_uten_hull_er_plasseringen_den_samme_som_foer():
    """En serie uten hull skal se ut akkurat som før 08.10.2026: rad i
    på plass i."""
    serie = _uker(0.1, 0.2, None, 0.4)
    g = nettsted.lusegraf(serie)
    steg = g["plott_bredde"] / 4
    assert [s["x"] for s in g["soyler"]] == [
        round(g["plott_x"] + steg * i, 1) for i in (0, 1, 3)]
    assert g["mangler"] == 0


def test_aarsskiftene_staar_paa_sin_plass_ogsaa_inne_i_hullet():
    """12020 mangler hele 2014–2017. Årsmerkene står likevel der årene
    begynner — en akse med fire år borte og alle årstallene på rad ville
    vært den samme løgnen som før, bare med etiketter."""
    med = nettsted.lusegraf(_serie_med_hull("2013-05-27", "2018-01-15"))
    uten = nettsted.lusegraf(_serie_med_hull("1999-01-01", "1999-01-02"))
    assert [a["x"] for a in med["aar"]] == [a["x"] for a in uten["aar"]]


def test_hullet_telles_i_seriens_eget_spenn_ogsaa_paa_en_lengre_akse():
    """Står grafen på syklusstripas akse, som kan begynne før første rad
    (klarert, ikke hos BarentsWatch ennå), er ukene før første rad ikke
    hull i serien. `mangler` er ukene MELLOM første og siste rad, som
    `manglende_uker()` regner dem, og søylene står på aksens plasser."""
    serie = _serie_med_hull("2018-11-26", "2018-12-10")
    alene = nettsted.lusegraf(serie)
    forste = dt.date.fromisoformat(serie[0]["dato"])
    start = (forste - dt.timedelta(weeks=20)).isoformat()
    paa_akse = nettsted.lusegraf(serie, (start, alene["ukeplasser"] + 20))
    assert alene["mangler"] == paa_akse["mangler"] == 3
    assert paa_akse["ukeplasser"] == alene["ukeplasser"] + 20
    steg = paa_akse["plott_bredde"] / paa_akse["ukeplasser"]
    assert paa_akse["soyler"][0]["x"] == round(paa_akse["plott_x"] + steg * 20, 1)
    # En serie som ikke får plass på aksen, er en feil og ikke en gjetning.
    with pytest.raises(ValueError):
        nettsted.lusegraf(serie, (start, 10))


def test_en_serie_som_ikke_er_en_rad_per_uke_kaster():
    """`_lusserie()` lover én rad per uke i stigende rekkefølge. En graf
    som gjettet, ville tegnet to søyler oppå hverandre uten å si fra."""
    serie = _uker(0.1, 0.2)
    with pytest.raises(ValueError):
        nettsted.lusegraf(serie + [dict(serie[-1])])


def test_siden_sier_at_hullet_er_tomrom():
    serie = _serie_med_hull("2013-05-27", "2018-01-15")
    g = nettsted.lusegraf(serie)
    html = " ".join(_side(lus_serie=serie, lusegraf=g).split())
    assert "<dt>Mangler hos kilden</dt><dd>243 uker</dd>" in html
    assert "243 uker der lokaliteten ikke står i kildens svar" in html
    # Uten hull: ingen slik etikett.
    g0 = nettsted.lusegraf(_uker(0.1, 0.2))
    assert "Mangler hos kilden" not in _side(lusegraf=g0)


# ==================================== oppsummeringssetningen
#
# Én setning øverst på lokalitetssiden, bare av målte fakta. Et ledd uten
# data utelates. Se `nettsted.lokalitetssammendrag` og docs/design/BRIEF.md.

def _rute(dato, fisk, rapport="2026-08-31"):
    return {"dato": dato, "har_fisk": fisk, "arter_tilstede": "",
            "antall_arter": "", "siste_rapport": rapport,
            "lokalitet_status": ""}


def _tekst(ledd):
    return "".join(b[1] if b[0] == "tekst" else b[2] for b in ledd)


def _fiskepaastand(ruter, uker, akva_dato="2026-09-22"):
    """Fiskepåstanden slik lokalitetssiden regner den, av et biomasselag."""
    lok = {"akva_dato": akva_dato, "eierskap_dato": akva_dato,
           "biolag": nettsted._biolagstripe(ruter, uker)}
    return nettsted.lokalitetspaastander(lok)["fisk"]


def test_fisk_oppgir_maanedsslutten_og_ikke_uka_vi_hentet():
    """DATOEN ER PÅSTANDENS. Til 20.10.2026 sa setningen «Fisk til stede
    siden uke 39» — uka VI så skiftet. Rapporten gjelder månedsslutten."""
    fisk = _fiskepaastand(
        [_rute("2026-09-15", "Nei", "2026-07-31"),
         _rute("2026-09-22", "Ja", "2026-08-31")],
        ["2026-09-15", "2026-09-22"])
    ledd = nettsted._fiskeledd(fisk)
    assert _tekst(ledd) == "fisk per 31.08.2026"
    assert ("tid", "2026-08-31", "31.08.2026") in ledd
    assert "uke 39" not in _tekst(ledd)


def test_samme_rapport_lest_to_ganger_er_EN_paastand():
    """Hendneset (10204): «7 av 7 observerte uker med fisk» var én rapport
    fra desember 2025, lest sju ganger."""
    biolag = nettsted._biolagstripe(
        [_rute(d, "Ja", "2025-12-31") for d in ("2026-09-15", "2026-09-22")],
        ["2026-09-15", "2026-09-22"])
    assert len(biolag["maaneder"]) == 1
    assert biolag["maaneder"][0]["sett"] == ["2026-09-15", "2026-09-22"]


def test_en_gammel_rapport_er_ukjent_og_ikke_ja():
    """En påstand eldre enn kildens grense er «ukjent», med datoen for siste
    rapport — ikke utelatt, og aldri «Ja»."""
    fisk = _fiskepaastand([_rute("2026-10-19", "Ja", "2025-12-31")],
                          ["2026-10-19"], akva_dato="2026-10-19")
    assert fisk["utgaatt"] and fisk["vist"] == "ukjent"
    # «UKJENT NÅ» ER SVARET, og rapportens eget står etter datoen (R1c).
    assert _tekst(nettsted._fiskeledd(fisk)) == \
        "fisk: ukjent nå · siste rapport 31.12.2025: ja"
    assert nettsted._fiskeledd(None) is None


def test_eier_utelates_for_personform_og_uten_navn():
    assert nettsted._eierledd({"navn": nettsted.EIER_PERSONFORM,
                               "personform": True}) is None
    assert nettsted._eierledd({"navn": "", "personform": False}) is None
    ledd = nettsted._eierledd({"navn": "SALMAR OPPDRETT AS",
                               "url": "/selskap/928957489/",
                               "siden": "2022-12-30", "flere": 0,
                               "personform": False})
    assert _tekst(ledd) == "eid av Salmar Oppdrett AS siden 2022"
    assert ("tid", "2022-12-30", "2022") in ledd


def _tidspost(dato, klasse=vesentlighet.VESENTLIG, forste=False):
    return {"dato": dato, "klasse": klasse, "forste": forste}


def test_endringer_telles_bare_vesentlige_i_vinduet():
    poster = [_tidspost("2026-10-05"), _tidspost("2026-09-28"),
              _tidspost("2026-09-28", vesentlighet.TEKNISK),
              _tidspost("2026-06-01"),                       # utenfor vinduet
              _tidspost("2026-01-01", forste=True)]
    ledd = nettsted._endringsledd(
        poster, [{"kilde": "akvakultur", "fra": "2026-01-01"}], "2026-10-05")
    assert _tekst(ledd) == "2 vesentlige endringer siste 12 uker"


def test_endringer_sier_fra_naar_vi_har_hentet_i_under_tolv_uker():
    """«0 endringer siste 12 uker» ville påstått at vi så etter i uker vi
    ikke så etter. Den seneste kildestarten avgrenser vinduet."""
    ledd = nettsted._endringsledd(
        [_tidspost("2026-08-24")],
        [{"kilde": "akvakultur", "fra": "2026-08-17"},
         {"kilde": "eierskap", "fra": "2026-09-02"}], "2026-10-05")
    assert _tekst(ledd) == "ingen vesentlige endringer siden 2. september 2026"
    assert ("tid", "2026-09-02", "2. september 2026") in ledd


def test_oppsummeringen_staar_oeverst_med_time_og_stor_forbokstav():
    html = _side(selskap={"navn": "", "orgnr": "", "url": "", "siden": "",
                          "antall": 0, "flere": 0, "personform": False})
    m = re.search(r'<ul class="lok-sammendrag">\s*<li>(.*?)</li>', html, re.S)
    assert m, "oppsummeringen mangler"
    setning = m.group(1)
    assert setning.startswith("Fisk per <time")
    assert '<time datetime="2026-08-31">31.08.2026</time>' in setning
    # Står over tilstanden, altså før faktalista.
    assert html.index("lok-sammendrag") < html.index('class="fakta"')


def test_ingen_ledd_gir_ingen_setning():
    html = _side(biolag=None, dekning_fra=[],
                 selskap={"navn": "", "orgnr": "", "url": "", "siden": "",
                          "antall": 0, "flere": 0, "personform": False})
    assert "lok-sammendrag" not in html


# ==================================== selskapssidens sammendrag

def _crad(eid, felt, fra, til, dato, kilde="akvakultur", slag="endret"):
    return {"entity_id": eid, "field": felt, "old_value": fra,
            "new_value": til, "change_type": slag, "source": kilde,
            "observed_at": dato, "forrige_observed_at": ""}


def test_selskapssiden_har_kart_og_omraader_i_hoyrespalta():
    """Stil.css avsnitt 11b. Høyrespalta står etter endringene og før
    lokalitetslista i markupen — det er rekkefølgen på telefon. Uten
    lokaliteter er det ingen høyrespalte og ingen to spalter."""
    html = _selskap()
    flat = " ".join(html.split())
    assert 'class="ark med-marg"' in html
    assert "1 av 1 lokalitet med tillatelse er tegnet" in flat
    assert '<a href="/produksjonsomrade/8/">8 Helgeland til Bodø</a>' in html
    assert (html.index('id="endringer-selskap"') < html.index('class="marg"')
            < html.index('id="lok-tittel"'))
    uten = _selskap(marg=None)
    assert 'class="marg"' not in uten and 'class="ark med-marg"' not in uten


def _selskapsfelles(endringer):
    from types import SimpleNamespace
    return SimpleNamespace(
        akva_dato="2026-10-05", eierskap_dato="2026-10-05",
        dekning_fra=[{"kilde": "akvakultur", "fra": "2026-01-05"}],
        akva={"10001": {"navn": "TESTHOLMEN"}, "10002": {"navn": "TESTVIKA"}},
        registerendringer=endringer)


def test_selskapets_endringer_teller_en_tillatelse_paa_to_lokaliteter_en_gang():
    felles = _selskapsfelles({
        "10001": [_crad("10001", "har_samdrift", "True", "False", "2026-09-28")],
        "10002": [_crad("10002", "har_samdrift", "True", "False", "2026-06-01")],
        "N-T-0001": [_crad("N-T-0001", "kapasitet", "780", "900",
                           "2026-09-21", kilde="eierskap")],
    })
    poster, vindu = nettsted._selskapsendringer(
        "912345678", ["10001", "10002"], ["N-T-0001"], felles)
    assert vindu["hele"] and vindu["uker"] == nettsted.SELSKAP_UKER
    # 10002 er utenfor vinduet; tillatelsen telles én gang.
    assert [(p["dato"], p["gjelder"]) for p in poster] == [
        ("2026-09-28", "lokalitet 10001"), ("2026-09-21", "tillatelse N-T-0001")]
    assert poster[0]["lokalitetsnavn"] == "Testholmen"


def test_selskapssiden_viser_en_koordinatflytting_bare_fra_100_meter():
    """Sjekket 08.10.2026, etter spørsmål: koordinatradene som står som
    vesentlige på 921668236 er Brudevikas (12237) flytting 05.10.2026,
    190,5 m — over terskelen, og riktig. Alle tolv endrede koordinatrader
    i changeloggen er klassifisert etter avstanden.

    `test_vesentlighet` låser regelen i modulen. Denne låser at
    selskapssiden får det samme svaret: radene kommer fra flere av
    selskapets lokaliteter i én liste, og bredde og lengde skal likevel
    leses som ett par per lokalitet. Leses de hver for seg, regnes
    lengdegraden ved ekvator, og en flytting på 24 m kan havne over.
    Koordinatene er de ekte, fra changeloggen."""
    def flytting(eid, fra, til):
        return [_crad(eid, "breddegrad", fra[0], til[0], "2026-10-05"),
                _crad(eid, "lengdegrad", fra[1], til[1], "2026-10-05")]
    felles = _selskapsfelles({
        # Brudevika, 190,5 m
        "10001": flytting("10001", ("62.116567", "5.420717"), ("62.11595", "5.4173")),
        # 45140, 24 m
        "10002": flytting("10002", ("66.629683", "13.10985"), ("66.629483", "13.110067")),
    })
    poster, _ = nettsted._selskapsendringer(
        "912345678", ["10001", "10002"], [], felles)
    assert sorted((p["entity_id"], p["felt"]) for p in poster) == [
        ("10001", "breddegrad"), ("10001", "lengdegrad")]


def test_selskapets_endringer_tar_med_tillatelser_det_har_gitt_fra_seg():
    """Et salg skal ikke være usynlig på selgerens side."""
    felles = _selskapsfelles({
        "N-T-0009": [_crad("N-T-0009", "eier_orgnr", "912345678",
                           "987654321", "2026-09-28", kilde="eierskap")],
    })
    poster, _ = nettsted._selskapsendringer("912345678", [], [], felles)
    assert [p["entity_id"] for p in poster] == ["N-T-0009"]


def test_selskapssiden_lukker_lange_lister_og_viser_tallet_oeverst():
    lokaliteter = [{"loknr": str(10000 + i), "navn": f"Lok {i}",
                    "original": f"LOK {i}", "kommune": "BODØ", "po_kode": "8",
                    "po_navn": "Helgeland til Bodø", "status": "gul",
                    "status_klasse": "lys-gul", "kapasitet": "780 tonn",
                    "egne_tillatelser": 1, "alle_tillatelser": 1,
                    "delt_slag": "egne",
                    "siden": "", "tillatelser": []}
                   for i in range(nettsted.SELSKAP_AAPEN_LISTE + 1)]
    html = _selskap(lokaliteter=lokaliteter,
                    lokaliteter_antall=len(lokaliteter))
    flat = " ".join(html.split())
    assert "Vis alle 11 lokalitetene" in flat
    i = html.index('id="akvakultur-lokaliteter"')
    assert html.rfind("<details", 0, i) > html.rfind("</details>", 0, i)
    # Kort liste: ingen lukking.
    assert "Vis den ene" not in " ".join(_selskap().split())
    assert '<a href="#endringer-selskap">0</a>' in html
    assert "vesentlige endringer siden" in flat


ENDRINGSTITTEL = re.compile(
    r'id="endringer-selskap-liste-tittel">(.*?)</p>', re.S)


def _tittelen(html: str) -> str:
    """Tabelltittelen slik leseren ser den: taggene borte og mellomrom
    slått sammen, som `publiseringsvakt.avsnittsfunn()` leser et avsnitt.
    Et ord som limes til neste i HTML-en, står limt her også."""
    m = ENDRINGSTITTEL.search(html)
    return " ".join(re.sub(r"<[^>]+>", "", m.group(1)).split()) if m else ""


def _endring(i: int) -> dict:
    return {"dato": "2026-09-14", "lokalitet": "", "lokalitetsnavn": "",
            "gjelder": f"N-T-{i:04d}", "etikett": "Kapasitet",
            "fra_felt": "kapasitet", "fra": "780 tonn",
            "til_felt": "kapasitet", "til": "900 tonn"}


@pytest.mark.parametrize("antall,hele,ventet", [
    (1, False, "1 vesentlig endring siden 2. september 2026, nyest først."),
    (4, False, "4 vesentlige endringer siden 2. september 2026, nyest først."),
    (4, True, "4 vesentlige endringer siste 13 uker, nyest først."),
    (nettsted.SELSKAP_AAPEN_LISTE + 1, False,
     f"De nyeste av {nettsted.SELSKAP_AAPEN_LISTE + 1} vesentlige endringer "
     "siden 2. september 2026, nyest først."),
    (nettsted.SELSKAP_AAPEN_LISTE + 1, True,
     f"De nyeste av {nettsted.SELSKAP_AAPEN_LISTE + 1} vesentlige endringer "
     "siste 13 uker, nyest først."),
])
def test_tabelltittelen_over_selskapets_endringer_har_ordskille(antall, hele, ventet):
    """«4 vesentlige endringersiden» sto på 147 selskapssider til
    23.11.2026, og «1 vesentlig endringsiden» på 15 til. `{% endif %}`
    sist på linja tok linjeskiftet (trim_blocks), og neste linje begynte
    med en blokktagg (lstrip_blocks). Alle fire grenene prøves: kort og
    lang liste, vindu fra dato og hele vinduet."""
    html = _selskap(endringer=[_endring(i) for i in range(antall)],
                    endringsvindu={"fra": "2026-09-02", "til": "2026-09-14",
                                   "hele": hele, "uker": 13})
    assert _tittelen(html) == ventet


@pytest.mark.skipif(
    not NETTSTED,
    reason="HAVBRUK_NETTSTED peker ikke på et bygget nettsted — "
           "bygg med `python nettsted.py --alle --ut <mappe>` først")
def test_ingen_selskapsside_limer_antallet_til_tidsrommet():
    """Samme prøve mot hver selskapsside i bygget: tittelen er antallet,
    et ordskille og tidsrommet, ikke «endringersiden»."""
    form = re.compile(r"(De nyeste av )?\d+ vesentlige? endring(er)? "
                      r"(siden \d{1,2}\. \w+ \d{4}|siste \d+ uker?), nyest først\.")
    sett, feil = 0, []
    for side in sorted((Path(NETTSTED) / "selskap").glob("*/index.html")):
        tittel = _tittelen(side.read_text(encoding="utf-8"))
        if not tittel:
            continue
        sett += 1
        if not form.fullmatch(tittel):
            feil.append(f"{side.parent.name}: {tittel}")
    assert sett, "fant ingen tabelltittel over selskapets endringer i bygget"
    assert not feil, f"{len(feil)} sider:\n  " + "\n  ".join(feil[:10])


# ==================================== ukas tre faktasetninger

def _h(slag, felt, eid, til=""):
    return {"type": slag, "kildefelt": felt, "entity_id": eid, "til": til}


def test_ukefakta_teller_ulike_entiteter_ikke_rader():
    ledet = [_h("eierskap", "eier_orgnr", "A-1"),
             _h("eierskap", "eier_navn", "A-1"),     # samme skifte, navnet
             _h("eierskap", "eier_orgnr", "A-2"),
             _h("ny", "eier_orgnr", "A-3"),          # ny i utvalget, ikke skifte
             _h("biomasse", "har_fisk", "1", "Ja"),
             _h("biomasse", "har_fisk", "2", "Nei"),
             _h("biomasse", "har_fisk", "3", "Nei"),
             _h("tillatelse", "kapasitet", "A-1"),
             _h("lokalitet", "kapasitet_midlertidig", "1")]
    alle = frozenset({"eierskap", "biomasselag", "akvakultur"})
    assert nettsted._ukefakta(ledet, alle) == [
        "2 tillatelser fikk ny eier.",
        "Fisk til stede: 1 lokalitet gikk fra nei til ja, 2 fra ja til nei.",
        "Kapasiteten endret seg på 1 tillatelse, og den midlertidige "
        "kapasiteten på 1 lokalitet.",
    ]


def test_ukefakta_teller_ogsaa_feltene_bak_en_samlet_eierrad():
    """Fra R1c (03.12.2026) leder navnet raden om et eierskifte, og
    organisasjonsnummeret står bak den (`slaa_sammen_eierfelt()`).
    Setningen teller fortsatt tillatelsene med en rad om nummeret: et
    selskap som bare skiftet navn, er ikke et eierskifte."""
    samlet = dict(_h("eierskap", "eier_navn", "A-1"),
                  detaljer=[_h("eierskap", "eier_orgnr", "A-1"),
                            _h("eierskap", "eier_type", "A-1")])
    navnebytte = _h("eierskap", "eier_navn", "A-2")
    assert nettsted._fikk_ny_eier([samlet, navnebytte]) == {"A-1"}
    assert nettsted._ukefakta([samlet, navnebytte], frozenset({"eierskap"})) == [
        "1 tillatelse fikk ny eier."]


def test_ukefakta_sier_ingen_naar_ingenting_skjedde():
    alle = frozenset({"eierskap", "biomasselag", "akvakultur"})
    assert nettsted._ukefakta([], alle) == [
        "Ingen tillatelser fikk ny eier.",
        "Ingen lokaliteter endret status for fisk til stede.",
        "Ingen kapasitet endret seg.",
    ]


def test_ukefakta_utelater_setningen_naar_kilden_ikke_ble_sammenlignet():
    """«Ingen» er en måling bare når vi så etter. Uka før biomasselaget
    kom, sier siden ingenting om fisk til stede."""
    assert nettsted._ukefakta([], frozenset({"eierskap", "akvakultur"})) == [
        "Ingen tillatelser fikk ny eier.",
        "Ingen kapasitet endret seg.",
    ]
    # Kapasitet bygger på to kilder; mangler én, står ikke setningen.
    assert nettsted._ukefakta([], frozenset({"eierskap"})) == [
        "Ingen tillatelser fikk ny eier."]


def test_ukefakta_kapasitet_paa_lokalitet_staar_selv_uten_eierskap():
    ledet = [_h("lokalitet", "kapasitet", "1"), _h("lokalitet", "kapasitet", "2")]
    assert nettsted._ukefakta(ledet, frozenset({"akvakultur"})) == [
        "Kapasiteten endret seg på 2 lokaliteter."]


def test_kapasitet_null_staar_med_registerets_ord_og_lokalitetens_tall():
    """«0 stykk» per tillatelse sto uten et ord til 08.10.2026, og ble
    lest som en feil hos oss. Noten sier at 0 er registerets verdi og
    viser lokalitetens kapasitet ved siden av — uten å si hvorfor."""
    flat = " ".join(_side(tillatelser_null_kapasitet=2,
                          kapasitet="5 000 000 stykk").split())
    assert "«0» er registerets egen verdi" in flat
    assert "5 000 000 stykk" in flat
    uten = " ".join(_side().split())
    assert "registerets egen verdi" not in uten


def test_er_null_skiller_null_fra_tomt():
    assert nettsted._er_null("0") and nettsted._er_null("0.0")
    assert not nettsted._er_null("") and not nettsted._er_null(None)
    assert not nettsted._er_null("375")


def test_selskapets_nyeste_endringer_staar_aapent_og_resten_bak_et_klikk():
    """Briefen: vesentlige endringer øverst på selskapssiden. Til
    08.10.2026 sto alle bak «Vis alle 83». Nå står de nyeste åpent, og de
    eldre i sin egen tabell bak et klikk — ingen rad står to ganger."""
    mal = (Path(__file__).resolve().parents[1] / "maler"
           / "selskap.html.j2").read_text(encoding="utf-8")
    assert "sel.endringer[:sel.nyeste_endringer]" in mal
    assert "sel.endringer[sel.nyeste_endringer:]" in mal
    assert 'endringstabell("endringer-selskap-eldre", eldre)' in mal
    assert nettsted.SELSKAP_NYESTE_ENDRINGER < nettsted.SELSKAP_AAPEN_LISTE
    # INGEN NYE TALL: delingen skal ikke skrive «de 78 eldre», som er et
    # tall siden ikke hadde — bare det samlede antallet, som alt står.
    assert "eldre|length" not in mal
    assert "forste|length" not in mal


def test_brodsmula_begynner_aldri_en_linje_med_skraastreken():
    """Skråstreken står etter leddet. Brytes brødsmula, slutter linja
    med «/», og den neste begynner med et navn."""
    css = (Path(__file__).resolve().parents[1] / "maler" / "stil.css"
           ).read_text(encoding="utf-8")
    assert ".sti li:not(:last-child)::after" in css
    assert ".sti li + li::before" not in css


def test_ukesidens_hovedsetning_staar_foer_faktalista():
    """Gjennomgangen 08.10.2026: hovedsetningen — hvor mange endringer, og
    hva slags — skal leses før de tre faktasetningene, som på forsiden.
    Til da sto faktalista i sidehodet, og hovedsetningen kom etter den."""
    mal = (Path(__file__).resolve().parents[1] / "maler"
           / "endringer-uke.html.j2").read_text(encoding="utf-8")
    hoved = mal.index('"endring", "endringer") }} i {{ u.vist }}')
    fakta = mal.index('<ul class="uke-fakta">')
    assert hoved < fakta
    assert mal.index("{% block innhold %}") < fakta, "faktalista står i sidehodet"



# ------------------------------------- uker over grensen per periode (3d)

def _perioder(*uker, siste=None, grense="0.5"):
    """`uker` er (lus, brakk) per uke; None for lus = ingen telling."""
    serie = _uker(*(v for v, _ in uker),
                  brakk={i for i, (_, b) in enumerate(uker) if b},
                  grense=(grense,) * len(uker))
    return nettsted.produksjonsperioder(serie, siste or serie[-1]["dato"]), serie


def test_brakk_deler_periodene_og_siste_er_inneværende():
    pp, _ = _perioder((0.6, False), (0.1, False), (None, True),
                      (0.2, False), (0.5, False), (0.7, False))
    assert pp["innevaerende"]["uker"] == 3
    assert pp["innevaerende"]["over"] == 2, "0,5 er PÅ grensa, og teller"
    assert pp["forrige"]["uker"] == 2 and pp["forrige"]["over"] == 1


def test_brakklagt_naa_gir_ingen_inneværende():
    pp, _ = _perioder((0.6, False), (0.1, False), (None, True))
    assert pp["innevaerende"] is None
    assert pp["forrige"]["over"] == 1


def test_borte_fra_kildens_siste_uke_gir_ingen_inneværende():
    pp, serie = _perioder((0.6, False), (0.1, False), siste="2030-01-07")
    assert pp["innevaerende"] is None and pp["forrige"]["uker"] == 2


def test_et_hull_avslutter_perioden():
    """En uke lokaliteten mangler i hos kilden: vi vet ikke om fisken
    sto der."""
    _, serie = _perioder((0.6, False), (0.1, False), (0.7, False))
    del serie[1]
    pp = nettsted.produksjonsperioder(serie, serie[-1]["dato"])
    assert pp["innevaerende"]["uker"] == 1
    assert pp["forrige"]["uker"] == 1


def test_halv_opp_som_barentswatch():
    """0,495 er over 0,5 hos BarentsWatch. MÅLT: tre lokalitetsuker der
    Pythons round() ville sagt nei."""
    assert nettsted._over_grensen("0.495", "0.5") is True
    assert nettsted._over_grensen("0.494", "0.5") is False
    assert nettsted._over_grensen("0.3", "") is None


def test_uke_uten_grense_er_ikke_under_den():
    pp, _ = _perioder((0.6, False), (0.6, False), grense="")
    assert pp["innevaerende"]["over"] == 0
    assert pp["innevaerende"]["uten_grense"] == 2


def test_siden_sier_at_periodegrensen_er_barentswatchs():
    serie = _uker(0.6, 0.1, None, 0.2, brakk={2}, grense=("0.5",) * 4)
    html = _side(lus_serie=serie, lusegraf=nettsted.lusegraf(serie))
    tekst = " ".join(html.split())
    assert "Inneværende produksjonsperiode" in tekst
    assert "Forrige produksjonsperiode" in tekst
    assert "der BarentsWatch melder «trolig uten fisk»" in tekst
    assert "1 av 2 målte uker over grensa" in tekst
    assert "uker med lusetall" not in tekst


# ==================================== konflikt mellom fisk og lus
#
# Samme periode, samme arter, motsatt svar: begge vises med dato, aldri
# slått sammen. Se `paastand.konflikt()` og `nettsted.fisk_mot_lus()`.

def _lusuke(dato, brakklagt, laks="True", land="False", slakte="False"):
    rad = dict(_uke_raa(), dato=dato, brakklagt=brakklagt,
               har_laksefisk=laks)
    rad.update(er_landbasert=land, er_slaktemerd=slakte)
    return rad


def _fisk_og_lus(rapport, har_fisk, lusuke, brakklagt, **lus):
    biolag = nettsted._biolagstripe(
        [_rute("2026-09-15", har_fisk, rapport) | {"arter_tilstede": "Laks"}],
        ["2026-09-15"])
    return _side(biolag=biolag, lus_serie=[_lusuke(lusuke, brakklagt, **lus)])


def test_b_uenige_om_samme_uke_vises_begge_med_dato():
    html = _fisk_og_lus("2026-08-31", "Ja", "2026-08-31", "True")
    flat = " ".join(html.split())
    # Tilstanden: begge påstandene, hver med sin kilde og dato.
    assert "Uenige:" in flat
    assert re.search(r'data-kilde="biomasselag" data-gjelder="2026-08-31"', html)
    assert re.search(r'class="uenige" data-kilde="lusetall" data-gjelder="2026-08-31" '
                     r'data-nivaa="vurdert"', html)
    # Tabellen: BarentsWatchs påstand for samme uke, merket uenige.
    assert '<strong class="uenige">uenige</strong>' in html


def test_b_uenige_telles_i_kvalitetsrapporten():
    """16 sider feilet i bygget 21.10.2026: «uenige» var den eneste påstanden
    uten nivå, og testbygget har ingen konflikt som kunne vist det."""
    import kvalitet

    k = kvalitet.Kvalitet()
    biolag = nettsted._biolagstripe(
        [_rute("2026-09-15", "Ja", "2026-08-31") | {"arter_tilstede": "Laks"}],
        ["2026-09-15"])
    _side(_maaler=k, biolag=biolag, lus_serie=[_lusuke("2026-08-31", "True")])
    assert k.hull["b_uenige_i_tilstanden"] == 1
    assert k.tilstand[("uenige", "vist")] == 1
    # Lusestatusen og den uenige påstanden: begge BarentsWatchs, begge vurdert.
    assert k.per_kilde[("lusetall", "vurdert")] == 2


def test_b_ulike_perioder_er_ikke_uenige_men_begge_star():
    """Hillersvik: rapporten for 30.09 og lusetallsuka 21.09 er to påstander
    om hver sin periode. Ingen «uenige», og begge står i tilstanden."""
    html = _fisk_og_lus("2026-09-30", "Ja", "2026-09-21", "True")
    assert "Uenige:" not in html and ">uenige<" not in html
    assert 'data-kilde="biomasselag" data-gjelder="2026-09-30"' in html
    assert 'data-kilde="lusetall" data-gjelder="2026-09-21"' in html


def test_a_landanlegg_er_utenfor_barentswatchs_univers():
    html = _fisk_og_lus("2025-12-31", "Ja", "2025-12-29", "True",
                        laks="False", land="True")
    assert "Uenige:" not in html and ">uenige<" not in html


def test_fisk_i_tilstanden_er_kildens_nyeste_svar_ogsaa_naar_laget_gaar_bakover():
    """12003, MÅLT 20.10.2026: primæren sa 31.08, reserven senere 31.07.
    Tilstanden følger nyeste henting, og en julirapport er utgått 19.10."""
    fisk = _fiskepaastand(
        [_rute("2026-09-22", "Ja", "2026-08-31"),
         _rute("2026-10-19", "Ja", "2026-07-31")],
        ["2026-09-22", "2026-10-19"], akva_dato="2026-10-19")
    assert fisk["herkomst"]["gjelder"] == "2026-07-31"
    assert fisk["utgaatt"] and fisk["vist"] == "ukjent"


# ==================================== lokalitetssiden i leserens ord
#
# R1c punkt 8 (03.12.2026). Toppen sier hva siste rapport sa, «vurdert»
# står som BarentsWatchs vurdering, tidslinja har datoen i overskriften, og
# grafens forklaring og «Uker uten tall» bruker vanlige ord. Ingenting er
# tatt bort: tellingene og datoene per kilde står ett klikk unna.

def _gammel_fisk(svar, rapport="2026-04-30", hentet="2026-09-15"):
    return nettsted._biolagstripe([_rute(hentet, svar, rapport)], [hentet])


@pytest.mark.parametrize("svar, sist", [("Nei", "nei"), ("Ja", "ja")])
def test_toppen_sier_ukjent_naa_og_hva_siste_rapport_sa(svar, sist):
    """Oppdraget, ordrett: «Fisk: ukjent nå · siste rapport 30.04.2026:
    nei». MÅLT på HEAD: 340 sider sa «Fisk ukjent, siste rapport …» uten
    svaret."""
    html = _side(biolag=_gammel_fisk(svar))
    linje = re.search(r'<ul class="lok-sammendrag">\s*<li>(.*?)</li>', html, re.S)
    assert re.sub(r"<[^>]+>", "", linje.group(1)).strip() == \
        f"Fisk: ukjent nå · siste rapport 30.04.2026: {sist}"
    assert '<time datetime="2026-04-30">30.04.2026</time>' in linje.group(1)
    # TILSTANDEN: «ukjent nå» er svaret, og rapportens eget står i den grå
    # linja med datoen sin, merket som kildens verdi.
    rad = " ".join(re.search(r"<dt>Fisk</dt>\s*<dd>(.*?)</dd>", html, re.S).group(1).split())
    assert '<span class="mangler" data-felt="paastand_utgaatt">ukjent nå</span>' in rad
    assert ('<span class="herkomst">Fiskeridir. · siste rapport '
            '<time datetime="2026-04-30">30.04.2026</time>: '
            f'<span data-felt="har_fisk">{sist}</span></span>') in rad


def test_alderen_avgjor_fortsatt_svaret():
    """Alder-regelen i BRIEF står: en utgått påstand er «ukjent», også når
    siden sier hva rapporten sa. Og en rapport som gjelder, har ikke
    «ukjent nå» eller noe svar etter datoen."""
    gammel = nettsted.lokalitetspaastander(
        {"akva_dato": "2026-09-14", "eierskap_dato": "2026-09-14",
         "biolag": _gammel_fisk("Ja")})["fisk"]
    assert (gammel["utgaatt"], gammel["vist"], gammel["sist"]) == (True, "ukjent", "ja")
    fersk = nettsted.lokalitetspaastander(
        {"akva_dato": "2026-09-14", "eierskap_dato": "2026-09-14",
         "biolag": _gammel_fisk("Ja", rapport="2026-08-31")})["fisk"]
    assert (fersk["utgaatt"], fersk["vist"], fersk["sist"]) == (False, "ja", "")
    assert nettsted.siste_fiskesvar(fersk) == ""
    html = _side()
    assert "ukjent nå" not in html
    assert _tekst(nettsted._fiskeledd(fersk)) == "fisk per 31.08.2026"


def test_et_svar_som_ikke_er_ja_eller_nei_staar_ikke_etter_datoen():
    """Bare kildens to ord er et svar på om det sto fisk der. En annen
    verdi vises ikke som et: datoen står alene, som før."""
    fisk = nettsted.lokalitetspaastander(
        {"akva_dato": "2026-09-14", "eierskap_dato": "2026-09-14",
         "biolag": _gammel_fisk("Ukjent")})["fisk"]
    assert fisk["utgaatt"] and fisk["sist"] == ""
    assert _tekst(nettsted._fiskeledd(fisk)) == \
        "fisk: ukjent nå · siste rapport 30.04.2026"
    rad = re.search(r"<dt>Fisk</dt>\s*<dd>(.*?)</dd>",
                    _side(biolag=_gammel_fisk("Ukjent")), re.S).group(1)
    assert 'data-felt="har_fisk"' not in rad
    assert "30.04.2026</time></span>" in rad


def test_vurdert_staar_som_barentswatchs_vurdering():
    """«Brakklagt» er BarentsWatchs slutning, og den grå linja sier hvem
    sin. MÅLT på HEAD: «· vurdert» sto på 1 033 sider, uten at noe sa hvem
    som hadde vurdert."""
    html = _fisk_og_lus("2026-08-31", "Ja", "2026-08-31", "True")
    flat = " ".join(html.split())
    lus = re.search(r"<dt>Lakselus</dt>\s*<dd>(.*?)</dd>", flat).group(1)
    assert ('<span data-felt="brakklagt">brakklagt</span> <span class="herkomst">'
            '<a href="/om/#lesing-alder">BarentsWatchs vurdering</a> · '
            '<time datetime="2026-08-31">uke 36, 2026</time></span>') in lus
    # Den uenige påstanden i fiskeraden er også BarentsWatchs, i sin egen
    # <dd> under fiskens.
    fisk, uenige = re.search(r'<dt>Fisk</dt>\s*<dd>(.*?)</dd>\s*<dd class="uenige"[^>]*>'
                             r"(.*?)</dd>\s*</div>", flat).groups()
    assert "Uenige:" not in fisk
    assert "Uenige:" in uenige and "BarentsWatchs vurdering</a> · " in uenige
    assert "· vurdert" not in flat
    # NIVÅET STÅR I MERKINGEN som før: det er den porten og kvalitetsrapporten leser.
    assert flat.count('data-nivaa="vurdert"') >= 2


def test_fiskeraden_holder_avsnittsgrensa_ogsaa_med_utgaatt_rapport_og_uenige():
    """Den lengste raden: «ukjent nå», siste rapports svar og BarentsWatch
    uenig om samme uke. MÅLT 03.12.2026 med publiseringsvakten på et
    delbygg: som ett avsnitt var den 115 tegn på 14 sider, og grensa er
    110. Hver kildes svar er nå sitt eget avsnitt."""
    import publiseringsvakt
    flat = " ".join(_fisk_og_lus("2026-04-30", "Nei", "2026-04-27", "False").split())
    a = flat.index("<dt>Fisk</dt>")
    rad = flat[a:flat.index("</div>", a)]
    avsnitt = [" ".join(re.sub(r"<[^>]+>", "", dd).split())
               for dd in re.findall(r"<dd[^>]*>(.*?)</dd>", rad)]
    assert avsnitt == [
        "ukjent nå Fiskeridir. · siste rapport 30.04.2026: nei",
        "Uenige: ikke brakklagt BarentsWatchs vurdering · uke 18, 2026"]
    assert max(map(len, avsnitt)) <= publiseringsvakt.AVSNITTSGRENSE
    # Sammen var de over: det er derfor de står hver for seg.
    assert len(" ".join(avsnitt)) > publiseringsvakt.AVSNITTSGRENSE


def test_et_oppgitt_lusetall_har_ingen_vurdering():
    html = " ".join(_side().split())
    lus = re.search(r"<dt>Lakselus</dt>\s*<dd>(.*?)</dd>", html).group(1)
    assert "voksne hunnlus" in lus and "vurdering" not in lus
    assert '<span class="herkomst">BarentsWatch · ' in lus


@pytest.mark.parametrize("utgiver, ventet", [
    ("BarentsWatch", "BarentsWatchs vurdering"),
    ("Lovdata", "Lovdatas vurdering"),
    # s, x og z får apostrof, og en forkortelse med punktum bøyes ikke.
    ("Havforsknings", "Havforsknings’ vurdering"),
    ("Fiskeridir.", "vurdering fra Fiskeridir."),
    ("", "kildens vurdering"),
    (None, "kildens vurdering"),
])
def test_vurderingen_navngir_den_som_har_vurdert(utgiver, ventet):
    assert visningsord.vurdering(utgiver) == ventet


_TO_KILDER = [{"kilde": "akvakultur", "fra": "2026-08-17"},
              {"kilde": "eierskap", "fra": "2026-09-02"}]


def _tidslinje(html: str) -> str:
    a = html.index('id="endringer-register"')
    return " ".join(html[a:html.index("</section>", a)].split())


def test_tidslinja_har_datoen_vi_begynte_i_overskriften():
    """Oppdraget: «Endringer siden vi begynte å følge med (17. august
    2026)». MÅLT på HEAD: «Observert av Kystloggen» og en post «Første
    henting» sto på alle 1 786 lokalitetssidene."""
    sek = _tidslinje(_side(dekning_fra=_TO_KILDER))
    assert ('<h2 id="observert-tittel">Endringer siden vi begynte å følge med '
            '(<time datetime="2026-08-17">17. august 2026</time>)</h2>') in sek
    for ordet in ("Observert av Kystloggen", "Første henting", "tidsakse-forste",
                  "Endringer vi har sett", "Vi begynte å følge med"):
        assert ordet not in sek, ordet
    # ENDRINGEN STÅR, og bare den: dagen vi begynte er ikke en post.
    assert sek.count("<li data-kilde=") == 1
    assert 'data-kilde="akvakultur" data-gjelder="2026-08-31"' in sek
    assert "Vi har ikke sett noen endringer." not in sek


def test_hver_kilde_med_sin_dato_staar_ett_klikk_unna():
    """Ingenting er slettet: datoene som sto i posten «Første henting»,
    står bak et klikk under lista, eldst først."""
    sek = _tidslinje(_side(dekning_fra=_TO_KILDER))
    a = sek.index('<details class="tallboks dekning-fra">')
    boks = sek[a:sek.index("</details>", a)]
    assert "<summary>Når vi begynte å følge hver kilde</summary>" in boks
    assert re.findall(r"<li>(.*?)</li>", boks) == [
        'Akvakulturregisteret: <time datetime="2026-08-17">17.08.2026</time>',
        'Tillatelsene: <time datetime="2026-09-02">02.09.2026</time>']
    assert "open" not in sek[a:a + 45], "lukket som standard"


def test_uten_endringer_sier_tidslinja_det_og_ikke_hvor_lenge():
    """983 av 1 786 sider hadde bare posten «Første henting» (MÅLT på
    HEAD). Uten den ville seksjonen stått tom. Setningen sier at vi ikke
    har sett noe, ikke «siden 17. august»: tillatelsene kom med 2.
    september, og oppsummeringen øverst har datoen der alt er dekket."""
    sek = _tidslinje(_side(endringer=[], dekning_fra=_TO_KILDER,
                           akva_dato="2026-10-19", eierskap_dato="2026-10-19"))
    assert '<p class="tomt">Vi har ikke sett noen endringer.</p>' in sek
    assert "<ol" not in sek and "<li data-kilde=" not in sek
    assert "Når vi begynte å følge hver kilde" in sek


def test_bare_tekniske_endringer_staar_bak_klikket_uten_tom_setning():
    sek = _tidslinje(_side(observert=[
        _post("versjon_gyldig_fra", "teknisk", "2026-10-05")]))
    assert "<summary>1 teknisk endring</summary>" in sek
    assert "Vi har ikke sett noen endringer." not in sek
    assert '<ol class="tidsakse tidsakse--observert">' not in sek
    # UTEN EN DATO Å SETTE, står overskriften uten parentes og uten klikk.
    assert ('<h2 id="observert-tittel">Endringer siden vi begynte å følge '
            'med</h2>') in sek
    assert "Når vi begynte å følge hver kilde" not in sek


def test_dagen_vi_begynte_er_fortsatt_en_post_i_dataene():
    """Posten bærer datoen og dekningen som før; det er malen som har
    flyttet dem. `vesentlige_i_vinduet()` teller den ikke, som før."""
    poster = nettsted._observert_historikk([], _TO_KILDER, None)
    assert [(p["forste"], p["dato"]) for p in poster] == [(True, "2026-08-17")]
    assert [d["fra"] for d in poster[0]["dekning"]] == ["2026-08-17", "2026-09-02"]
    vindu = nettsted.endringsvindu("2026-10-19", _TO_KILDER, 12)
    assert nettsted.vesentlige_i_vinduet(poster, vindu) == []


def test_rapporten_slik_vi_leste_den_staar_bak_et_klikk_uten_telling_paa_det():
    """«Hentet N ganger» var ordene på klikket, på 1 076 sider (MÅLT på
    HEAD). Nå sier klikket hva som ligger bak, og tellingen står bak det."""
    html = " ".join(_side().split())
    a = html.index('<table id="biomasselag-uke"')
    boks = html[html.rindex("<details", 0, a):a]
    assert "<summary>Rapporten slik vi leste den, uke for uke</summary>" in boks
    assert 'id="biomasselag-uke-tittel">Hentet 1 gang ' in boks
    assert not re.search(r"<summary>[^<]*Hentet", html)


def test_grafens_forklaring_bruker_vanlige_ord():
    """«tom» og «tynn strek», der det sto «tomrom» og «hårstrek», i
    tegnforklaringen og i beskrivelsen en skjermleser får."""
    serie = _serie_med_hull("2013-05-27", "2018-01-15")
    html = " ".join(_side(lus_serie=serie, lusegraf=nettsted.lusegraf(serie)).split())
    assert '<span class="tegn">tom: ingen rapport</span>' in html
    assert '<span class="tegn">tynn strek: målt null</span>' in html
    beskrivelse = re.search(r'<desc id="lusegraf-tekst">(.*?)</desc>', html).group(1)
    assert "står tomme på sin plass i tiden" in beskrivelse
    assert "har en tynn strek på nullinja" in beskrivelse
    for ordet in ("tomrom", "hårstrek", "uforklart"):
        assert ordet not in re.sub(r"<!--.*?-->", "", html), ordet


def test_stripas_forklaring_sier_hva_vurderingen_bygger_paa():
    """Kildens egen regel, lest i API-dokumentasjonen for `isFallow`
    (arkivert 02.11.2026): ikke rapportert lus på fire uker eller mer."""
    import tidsakse  # noqa: F401  (stripa leser tidsaksens navn)
    f = {"felt": "grunn", "navn": "Drift", "nivaa": "vurdert",
         "tekst": "Brakklagt er BarentsWatchs vurdering: anlegget "
                  "har ikke rapportert lus på fire uker eller mer.",
         "mer": ["I drift er de andre ukene i tellingen."],
         "herkomst": {"kilde": "lusetall", "kort": "BarentsWatch",
                      "gjelder": "2026-11-02", "vist": "uke 45, 2026"}}
    mal = nettsted._miljo().from_string(
        '{% from "paastand.html.j2" import herkomst %}'
        '<dd>{{ f.tekst }}</dd>{% for l in f.get("mer", []) %}<dd>{{ l }}</dd>{% endfor %}'
        '<dd>{{ herkomst(f.herkomst, merknad="vurdert") }}</dd>')
    ut = mal.render(f=f)
    assert ut.count("<dd>") == 3
    assert ('<a href="/om/#lesing-alder">BarentsWatchs vurdering</a> · '
            '<time datetime="2026-11-02">uke 45, 2026</time>') in ut
    kilde = (Path(__file__).resolve().parents[1] / "maler"
             / "lokalitet.html.j2").read_text(encoding="utf-8")
    assert '{%- for linje in f.get("mer", []) %}' in kilde


# ---- en rapport kilden ikke viser lenger (R1c, 07.12.2026)
#
# Toppen og «Tilstanden nå» følger kildens NYESTE SVAR. Månedstabellen har
# hver måned vi har sett. De er ulike når kilden går bakover, og raden
# kilden ikke viser lenger, sier når vi sist så den. MÅLT 05.12.2026 på
# portens bygg: 1 av 1 076 sider med fiskerad, 19135.

def _bakover():
    """19135 slik kilden svarte: 31.07 «ja» ved hentingen 10.09, 31.08
    «nei» i hentingene 15.09–26.10, og 31.07 «ja» igjen fra 02.11."""
    ruter = [_rute("2026-09-10", "Ja", "2026-07-31"),
             _rute("2026-09-15", "Nei", "2026-08-31"),
             _rute("2026-10-26", "Nei", "2026-08-31"),
             _rute("2026-11-02", "Ja", "2026-07-31"),
             _rute("2026-11-30", "Ja", "2026-07-31")]
    return nettsted._biolagstripe(ruter, [r["dato"] for r in ruter])


def test_en_maaned_kilden_ikke_viser_lenger_har_datoen_vi_sist_saa_den():
    assert [(m["dato"], m["har_fisk"], m["sist_sett"]) for m in _bakover()["maaneder"]] == [
        ("2026-07-31", "Ja", ""), ("2026-08-31", "Nei", "2026-10-26")]


def test_vanlig_framdrift_merker_ingen_maaned():
    """Måned for måned framover er ingen rad nyere enn kildens nyeste
    svar. Heller ikke når kilden retter svaret for SAMME måned."""
    ruter = [_rute("2026-09-10", "Ja", "2026-07-31"),
             _rute("2026-09-15", "Ja", "2026-08-31"),
             _rute("2026-10-26", "Nei", "2026-08-31"),
             _rute("2026-11-02", "Nei", "2026-09-30")]
    maaneder = nettsted._biolagstripe(ruter, [r["dato"] for r in ruter])["maaneder"]
    assert [(m["dato"], m["sist_sett"]) for m in maaneder] == [
        ("2026-07-31", ""), ("2026-08-31", ""), ("2026-09-30", "")]
    assert maaneder[1]["for"] == ["Ja"]
    assert nettsted._rapportmaaneder([]) == []


def test_raden_er_merket_og_toppen_folger_kildens_nyeste_svar():
    html = " ".join(_side(biolag=_bakover()).split())
    tabell = re.search(r'<table id="biomasselag-maaned".*?</table>', html).group(0)
    hoder = re.findall(r'<th scope="row">(.*?)</th>', tabell)
    assert hoder == [
        '<time datetime="2026-08-31">31.08.2026</time> <span class="sist-sett">sist sett '
        'hos Fiskeridir. <time datetime="2026-10-26">26.10.2026</time></span>',
        '<time datetime="2026-07-31">31.07.2026</time>']
    # Toppen og tilstanden sier 31.07, kildens nyeste svar, ikke 31.08.
    topp = re.search(r'<ul class="lok-sammendrag">\s*<li>(.*?)</li>', html).group(1)
    assert 'datetime="2026-07-31"' in topp and "2026-08-31" not in topp
    fisk = re.search(r"<dt>Fisk</dt>\s*<dd>(.*?)</dd>", html).group(1)
    assert 'datetime="2026-07-31"' in fisk and "2026-08-31" not in fisk
    # Og /om/ forklarer ordene.
    om = " ".join(_om().split())
    assert ("«Sist sett hos Fiskeridir.» ved en måned: de viser ikke den rapporten "
            "lenger.") in om


def test_en_side_uten_slik_maaned_har_ikke_merket():
    assert "sist-sett" not in _side()
    assert "sist-sett" not in _side(biolag=_gammel_fisk("Nei"))


# ---- de samme ordene på hver lokalitetsside i bygget
#
# Prøvene over viser at malen kan si det. Disse viser at hver side i
# bygget sier det, og at ingen av de gamle ordene står igjen. MÅLT
# 03.12.2026 på et delbygg av alle 1 786 lokalitetssidene: 340 med «ukjent
# nå» om fisken (333 der siste rapport sa nei, 7 der den sa ja), 1 033 med
# «BarentsWatchs vurdering» (1 498 linjer), 983 uten en eneste endring.

_trenger_lokalitetssider = pytest.mark.skipif(
    not NETTSTED or not (Path(NETTSTED) / "lokalitet").is_dir(),
    reason="HAVBRUK_NETTSTED peker ikke på et bygget nettsted med "
           "lokalitetssider — bygg med `python nettsted.py --alle --ut "
           "<mappe>` først")

# Ordene som sto på lokalitetssiden til R1c, og som en leser fra næringa
# ikke kan. «Øyeblikksbilde» står bare i «Siter» og hører til ordlista
# (punkt 2), ikke hit.
_GAMLE_ORD = ("Første henting", "Observert av Kystloggen", "tidsakse-forste",
              "tomrom", "hårstrek", "uforklart", "<dt>Uten tall</dt>",
              "· vurdert", "Fisk ukjent, siste rapport")


@pytest.fixture(scope="module")
def lokalitetsutdrag() -> list[dict]:
    """Det prøvene under leser av hver lokalitetsside i bygget, hentet i
    ETT gjennomløp. Sidene er 376 MB til sammen, så utdraget og ikke siden
    blir liggende i minnet."""
    rad = lambda navn, side: re.search(                     # noqa: E731
        rf'<div([^>]*)>\s*<dt>{navn}</dt>\s*<dd>(.*?)</dd>\s*</div>', side)
    ut = []
    for fil in sorted((Path(NETTSTED) / "lokalitet").glob("*/index.html"),
                      key=lambda p: int(p.parent.name)):
        side = " ".join(fil.read_text(encoding="utf-8").split())
        topp = re.search(r'<ul class="lok-sammendrag">(.*?)</ul>', side)
        tid = re.search(r'<section class="seksjon" id="endringer-register".*?</section>',
                        side)
        fisk, lus = rad("Fisk", side), rad("Lakselus", side)
        maaned = re.search(r'<table id="biomasselag-maaned".*?</table>', side)
        ut.append({
            "nr": fil.parent.name,
            "topp": " ".join(re.sub(r"<[^>]+>", " ", topp.group(1)).split()) if topp else "",
            "fisk": fisk.group(2) if fisk else None,
            "lus": lus.group(2) if lus else None,
            "lus_merke": lus.group(1) if lus else "",
            "tidslinje": tid.group(0) if tid else "",
            # Månedene i månedsrapportene, med «sist sett» der det står.
            # Bare den tabellen: uketabellen bak klikket har også rader
            # merket med måneden.
            "maaneder": re.findall(
                r'<tr data-kilde="biomasselag" data-gjelder="(\d{4}-\d\d-\d\d)"[^>]*> '
                r'<th scope="row"><time [^>]*>[^<]*</time>(?: <span class="sist-sett">sist sett '
                r'hos Fiskeridir\. <time datetime="(\d{4}-\d\d-\d\d)">\d\d\.\d\d\.\d{4}'
                r"</time></span>)?</th>",
                (maaned.group(0) if maaned else "")),
            "sist_sett_i_alt": side.count('class="sist-sett"'),
            "gamle": [o for o in _GAMLE_ORD if o in side],
            "hentet_paa_klikket": bool(re.search(r"<summary>[^<]*Hentet", side)),
            "vurdert_merker": len(re.findall(
                r'<(?!td\b)\w+[^>]*data-nivaa="vurdert"', side)),
            "vurdert_linjer": side.count(
                '<a href="/om/#lesing-alder">BarentsWatchs vurdering</a>'),
            "tegn": (side.count('<span class="tegn">tom: ingen rapport</span>'),
                     side.count('<span class="tegn">tynn strek: målt null</span>')),
            "graf": 'id="lusegraf-tekst"' in side,
        })
    return ut


@_trenger_lokalitetssider
def test_ingen_lokalitetsside_har_de_gamle_ordene(lokalitetsutdrag):
    """Ordlista i R1c punkt 8, på hver side: ingen «Første henting»,
    «Observert av Kystloggen», «tomrom», «hårstrek», «uforklart», «Uten
    tall» alene eller «· vurdert», og ingen telling på klikket."""
    assert len(lokalitetsutdrag) > 1500, len(lokalitetsutdrag)
    feil = [(s["nr"], s["gamle"]) for s in lokalitetsutdrag if s["gamle"]]
    assert not feil, f"{len(feil)} sider: {feil[:5]}"
    paa_klikket = [s["nr"] for s in lokalitetsutdrag if s["hentet_paa_klikket"]]
    assert not paa_klikket, paa_klikket[:5]
    # Grafens tegnforklaring: de to nye ordene, like mange ganger, på hver
    # side med graf.
    med_graf = [s for s in lokalitetsutdrag if s["graf"]]
    skjeve = [(s["nr"], s["tegn"]) for s in med_graf
              if not s["tegn"][0] or s["tegn"][0] != s["tegn"][1]]
    assert len(med_graf) > 900 and not skjeve, (len(med_graf), skjeve[:5])


@_trenger_lokalitetssider
def test_hver_side_med_utgaatt_fiskerapport_sier_hva_den_sa(lokalitetsutdrag):
    """Toppen og tilstanden sier det samme: «ukjent nå», datoen for siste
    rapport og svaret i den. Og ingen side sier «ukjent nå» ett sted og
    noe annet et annet."""
    topp = re.compile(r"Fisk: ukjent nå · siste rapport (\d\d\.\d\d\.\d{4})(?: : (ja|nei))?")
    raden = re.compile(
        r'<span class="mangler" data-felt="paastand_utgaatt">ukjent nå</span> '
        r'<span class="herkomst">Fiskeridir\. · siste rapport '
        r'<time datetime="\d{4}-\d\d-\d\d">(\d\d\.\d\d\.\d{4})</time>'
        r'(?:: <span data-felt="har_fisk">(ja|nei)</span>)?</span>')
    feil, svar = [], {"ja": 0, "nei": 0, None: 0}
    for s in lokalitetsutdrag:
        t = topp.search(s["topp"])
        utgaatt = bool(s["fisk"]) and 'data-felt="paastand_utgaatt"' in s["fisk"]
        if not utgaatt:
            if t or "ukjent nå" in s["topp"]:
                feil.append((s["nr"], "toppen sier ukjent nå, tilstanden ikke"))
            continue
        r = raden.search(s["fisk"])
        if not r or not t or t.groups() != r.groups():
            feil.append((s["nr"], s["topp"][:70], s["fisk"][:160]))
            continue
        svar[r.group(2)] += 1
    assert not feil, f"{len(feil)} sider: {feil[:4]}"
    # MÅLT 03.12.2026: 333 nei og 7 ja. Ingen uten svar: rapporten sier
    # alltid ja eller nei.
    assert svar["nei"] > 200 and svar["ja"] >= 1 and svar[None] == 0, svar


@_trenger_lokalitetssider
def test_hver_vurdering_i_bygget_navngir_barentswatch(lokalitetsutdrag):
    """«Brakklagt» er BarentsWatchs slutning, og den grå linja sier det:
    like mange «BarentsWatchs vurdering» som påstander merket `vurdert`.
    Unntaket er lusepåstanden som er utgått: der er svaret «ukjent nå»,
    og det er vårt."""
    feil, linjer, utgaatte = [], 0, 0
    for s in lokalitetsutdrag:
        utgaatt = int(bool(s["lus"]) and 'data-nivaa="vurdert"' in s["lus_merke"]
                      and 'data-felt="paastand_utgaatt"' in s["lus"])
        if s["vurdert_linjer"] != s["vurdert_merker"] - utgaatt:
            feil.append((s["nr"], s["vurdert_linjer"], s["vurdert_merker"], utgaatt))
        if s["lus"] and 'data-felt="brakklagt"' in s["lus"] \
                and '<a href="/om/#lesing-alder">BarentsWatchs vurdering</a> · <time' \
                not in s["lus"]:
            feil.append((s["nr"], s["lus"][:160]))
        if s["fisk"] and "Uenige:" in s["fisk"] \
                and "BarentsWatchs vurdering</a>" not in s["fisk"]:
            feil.append((s["nr"], s["fisk"][:200]))
        linjer += s["vurdert_linjer"]
        utgaatte += utgaatt
    assert not feil, f"{len(feil)} funn: {feil[:4]}"
    # MÅLT 03.12.2026: 1 498 linjer, og 2 utgåtte lusepåstander uten.
    assert linjer > 1000 and utgaatte < 50, (linjer, utgaatte)


@_trenger_lokalitetssider
def test_hver_tidslinje_i_bygget_har_datoen_i_overskriften(lokalitetsutdrag):
    """Overskriften sier når vi begynte, hver kilde med sin dato står bak
    klikket under lista, og en side uten poster sier at vi ikke har sett
    noe. Aldri begge deler, aldri ingen av dem."""
    overskrift = re.compile(
        r'<h2 id="observert-tittel">Endringer siden vi begynte å følge med '
        r'\(<time datetime="(\d{4}-\d\d-\d\d)">\d{1,2}\. \w+ \d{4}</time>\)</h2>')
    dekning = re.compile(
        r'<details class="tallboks dekning-fra"> <summary>Når vi begynte å følge '
        r'hver kilde</summary> <ul class="dekningsliste">(.*?)</ul> </details>')
    feil, tomme = [], 0
    for s in lokalitetsutdrag:
        sek = s["tidslinje"]
        o, d = overskrift.search(sek), dekning.search(sek)
        if not o or not d:
            feil.append((s["nr"], "overskrift eller kildeliste mangler"))
            continue
        datoer = re.findall(r'<li>[^<:]+: <time datetime="(\d{4}-\d\d-\d\d)">'
                            r'\d\d\.\d\d\.\d{4}</time></li>', d.group(1))
        # Overskriftens dato er den eldste av kildenes.
        if not datoer or o.group(1) != min(datoer):
            feil.append((s["nr"], o.group(1), datoer))
        poster = sek.count("<li data-kilde=")
        tom = "Vi har ikke sett noen endringer." in sek
        if tom == bool(poster):
            feil.append((s["nr"], "poster og tom setning", poster, tom))
        tomme += tom
    assert not feil, f"{len(feil)} sider: {feil[:4]}"
    assert tomme > 500, tomme


@_trenger_lokalitetssider
def test_en_maaned_nyere_enn_toppen_viser_er_merket_i_bygget(lokalitetsutdrag):
    """På hver side: en måned i månedsrapportene er merket «sist sett» hvis
    og bare hvis den er nyere enn datoen toppen og tilstanden viser. Til
    R1c sto raden umerket, og siden så ut til å motsi seg selv."""
    feil, merket, med_tabell = [], [], 0
    for s in lokalitetsutdrag:
        if s["sist_sett_i_alt"] != sum(bool(sist) for _, sist in s["maaneder"]):
            feil.append((s["nr"], "merke utenfor månedsrapportene"))
        if not s["maaneder"]:
            continue
        med_tabell += 1
        vist = re.search(r'<time datetime="(\d{4}-\d\d-\d\d)"', s["fisk"] or "")
        if not vist:
            feil.append((s["nr"], "månedsrapporter uten fiskerad"))
            continue
        for mnd, sist in s["maaneder"]:
            if (mnd > vist.group(1)) != bool(sist) or (sist and sist <= mnd):
                feil.append((s["nr"], mnd, vist.group(1), sist))
            if sist:
                merket.append((s["nr"], mnd, sist))
    assert not feil, f"{len(feil)} funn: {feil[:5]}"
    # MÅLT 07.12.2026: 1 076 sider med månedsrapporter, og én merket rad
    # (19135: 31.08.2026, sist sett 26.10.2026).
    assert med_tabell > 900 and len(merket) < 50, (med_tabell, merket[:5])


# ==================================== beviset
#
# Per kilde: dato, sha256 og om fila er stemplet med OpenTimestamps.
# Ingen lenke til kroppen — datarepoet er privat med vilje.

def test_beviset_viser_dato_sum_og_stempel_og_lenker_ikke_til_kroppen():
    html = _side()
    a = html.index('id="bevis"')
    boks = html[a:html.index("</details>", a)]
    flat = " ".join(boks.split())
    assert "Akvakulturregisteret" in flat
    assert '<time datetime="2026-09-14">14.09.2026</time>' in boks
    # Summen i grupper på åtte: ni siffer på rad leses av porten som et
    # organisasjonsnummer (`_hash_vist`).
    assert "sha256 efe1c088 4c4e39d2 0b7d775a 363d0000" in flat
    assert "stemplet med OpenTimestamps" in flat
    # Bak et klikk, lukket som standard.
    assert '<details class="tallboks bevis" id="bevis">' in html
    for ord_ in ("arkiv", ".json.gz", ".parquet", "havbruk-radar-data"):
        assert ord_ not in boks, ord_


def test_stempelet_proves_mot_fila_og_ikke_mot_navnet(datamappe, tmp_path,
                                                       monkeypatch):
    """Står fila i et manifest med en ANNEN sum, er den ikke stemplet."""
    import hashlib

    from core import snapshot as snap

    fil = snap.RAW_DIR / "akvakultur" / "2026-09-14.parquet"
    sha = hashlib.sha256(fil.read_bytes()).hexdigest()
    sti = "havbruk-radar-data/data/raw/akvakultur/2026-09-14.parquet"
    stempler = tmp_path / "stempler"
    stempler.mkdir()
    monkeypatch.setattr(nettsted, "DATA_DIR", tmp_path)

    m = stempler / "2026-09-15.manifest.txt"
    m.write_text(f"# test\n{sha}  {sti}\n", encoding="utf-8")
    (stempler / "2026-09-15.manifest.txt.ots").write_bytes(b"x")
    assert nettsted.bevis(("akvakultur",))[0]["stempel"] == "venter"

    (stempler / "2026-09-15.manifest.txt.komplett.ots").write_bytes(b"x")
    b = nettsted.bevis(("akvakultur",))[0]
    assert (b["stempel"], b["manifest"]) == ("komplett", "2026-09-15")

    m.write_text(f"# test\n{'0' * 64}  {sti}\n", encoding="utf-8")
    assert nettsted.bevis(("akvakultur",))[0]["stempel"] == ""


# ==================================== kvalitetsrapporten
#
# JSON + én kort side per bygg. Påstandene telles mens sidene bygges,
# teksten måles av den ferdige HTML-en. Se kvalitet.py.

def test_kvalitetsrapporten_teller_det_sidene_viser(datamappe, tmp_path):
    import json

    ut = tmp_path / "nettsted"
    logg, _tider = nettsted.skriv_alle(ut)
    rapport = json.loads((ut / "kvalitet.json").read_text(encoding="utf-8"))
    assert rapport == logg.kvalitet
    assert rapport["lokalitetssider"] == logg.sider == 2
    # Hver lokalitetsside har stedet i tilstanden — det står alltid.
    assert rapport["tilstand"]["sted"]["vist"] == 2
    # Teksten er målt av sidene, og porten er grønn på dem.
    tekst = rapport["tekst"]
    import publiseringsvakt
    lange = [f"{s.relative_to(ut)}: {f.utdrag}" for s in ut.rglob("*.html")
             if "pagefind" not in s.parts
             for f in publiseringsvakt.sidefunn(s.relative_to(ut).as_posix(),
                                                s.read_text(encoding="utf-8"))]
    assert tekst["avsnitt_over_grensa"] == 0, lange
    assert tekst["paastander_uten_kilde_eller_dato"] == 0
    assert tekst["synlige_ord"]["lokalitet"]["sider"] == 2
    # Siden er kort, og den lenker til hele rapporten.
    side = (ut / "kvalitet" / "index.html").read_text(encoding="utf-8")
    assert 'href="/kvalitet.json"' in side
    assert "Avsnitt over 110 tegn" in side
    # Navnet på sidetypen, ikke nøkkelen i JSON-en.
    assert '<th scope="row">Lokalitetslista</th>' in side
    assert "indeks-lokalitet" not in side
    om = (ut / "om" / "index.html").read_text(encoding="utf-8")
    assert 'href="/kvalitet/"' in om


def test_kvalitetsrapporten_teller_hullene_a_til_g():
    import kvalitet

    k = kvalitet.Kvalitet()
    lok = {"paastander": {
        "fisk": {"verdi": "Ja", "vist": "ukjent", "utgaatt": True,
                 "nivaa": "oppgitt", "herkomst": {"kilde": "biomasselag"}},
        "kapasitet": {"verdi": "428,74 tonn", "utgaatt": False, "nivaa": "oppgitt",
                      "herkomst": {"kilde": "akvakultur"}},
        "mtb": {"verdi": "585 tonn", "utgaatt": False, "nivaa": "oppgitt",
                "herkomst": {"kilde": "eierskap"}},
        "uenige": None},
        "fisk_mot_lus": [{"konflikt": True}, {"konflikt": False}],
        "samme_posisjon": [{"loknr": "40317"}], "tillatelser_oppgitt": 0}
    k.lokalitet(lok)
    assert k.hull["a_ja_eldre_enn_grensa"] == 1 and k.hull["a_vist_som_ja"] == 0
    assert k.hull["b_uenige_maaneder"] == 1 and k.hull["c_ulike"] == 1
    assert k.hull["g_delt_posisjon"] == 1 and k.hull["g_uten_tillatelser"] == 1
    assert k.tilstand[("fisk", "ukjent")] == 1


# ---- eierskapshistorikken etter rødt lag 04.11.2026 (F1, F2) ----------

def test_vasket_tillatelsesnummer_staar_ikke_to_ganger(tmp_path, monkeypatch):
    """F1. Snapshotet fra 02.09.2026 skrev N-Ø-0006 som N-_-0006, og det
    står (regel 2). Versjonen med riktig nummer kommer ved siden av, og
    sammenslåingen skal gi overføringen ÉN gang, under det ekte nummeret."""
    from core import snapshot as snap
    from core.contract import Observation

    monkeypatch.setattr(snap, "RAW_DIR", tmp_path / "raw")

    def versjon(nr, hentet):
        return [Observation(entity_id=f"{nr}|2012000094",
                            entity_type="overforing",
                            entity_name=f"{nr} 2012-09-10", field=felt,
                            value=verdi, source="eierskap_historikk",
                            observed_at="2012-12-31", fetched_at=hentet)
                for felt, verdi in (("tillatelse_nr", nr),
                                    ("mottaker_orgnr", "958023685"),
                                    ("mottaker_type", "AS"),
                                    ("journal_dato", "2012-09-10"),
                                    ("journal_nr", "2012000094"))]

    snap.write(versjon("N-_-0006", "2026-09-02T19:43:16+00:00"), "2012-12-31")
    snap.write(versjon("N-Ø-0006", "2026-11-04T12:00:00+00:00"), "2012-12-31")

    ovf = nettsted._overforinger()
    assert sorted(ovf) == ["N-Ø-0006|2012000094"]
    assert ovf["N-Ø-0006|2012000094"]["tillatelse_nr"] == "N-Ø-0006"


def test_kom_til_regner_ogsaa_tillatelser_selskapet_har_gitt_fra_seg():
    """F2. «Gikk ut» ble bygget av alle tillatelser og «Kom til» bare av
    dem selskapet eier nå. Lerøy Aurora AS sto med «2 kommet til» og
    eldste overføring hit 24.12.2021; kroppene har 12, eldst 05.11.2009.
    En tillatelse som gikk ut, kom en gang til."""
    from types import SimpleNamespace

    felles = SimpleNamespace(
        bevis_selskap=[],
        tillatelser_per_eier={"912345678": ["N-T-0001"]},
        eierskap={"N-T-0001": {"eier_navn": "TESTLAKS AS",
                               "eier_orgnr": "912345678",
                               "lokaliteter": "10001"}},
        enhet={}, enhet_dato="2026-09-14", eierskap_dato="2026-09-14",
        akva_dato="2026-09-14", akva={"10001": {"navn": "TESTHOLMEN"}},
        dekning_fra=[], registerendringer={}, former={},
        overforinger_per_tillatelse={
            "N-T-0001": [
                {"tillatelse_nr": "N-T-0001", "journal_dato": "2021-12-24",
                 "rekkefolge": "1", "mottaker_orgnr": "912345678",
                 "mottaker_navn": "TESTLAKS AS"}],
            "T-G-0010": [
                {"tillatelse_nr": "T-G-0010", "journal_dato": "2009-11-05",
                 "rekkefolge": "1", "mottaker_orgnr": "912345678",
                 "mottaker_navn": "TESTLAKS AS"},
                {"tillatelse_nr": "T-G-0010", "journal_dato": "2022-03-01",
                 "rekkefolge": "2", "mottaker_orgnr": "987654321",
                 "mottaker_navn": "ANDRE TESTVIK AS"}]})

    sel = nettsted.bygg_selskap("912345678", felles)

    inn = sorted((o["tillatelse"], o["dato"]) for o in sel["eierskapslinje"]
                 if o["retning"] == "inn")
    assert inn == [("N-T-0001", "2021-12-24"), ("T-G-0010", "2009-11-05")]
    assert sel["kom_til"] == 2 and sel["gikk_ut"] == 1
    assert sel["i_arkivet_siden"] == "2009-11-05"


# ---- kapasiteten: hver enhet for seg, alle tillatelsene (rødt lag F5) ----

def test_tillatelse_i_annen_enhet_holdes_ikke_utenfor():
    """F5. /lokalitet/34777/ sa «2 500 000 stykk · 1 tillatelse» med to
    koblede tillatelser; M-AE-0059 (44,8 tonn) sto utenfor uten at siden
    sa det. Nå står hver enhet med sin sum og sitt antall."""
    k = nettsted._tillatelsenes_kapasitet({
        "M-AE-0045": {"kapasitet": "2500000", "kapasitet_enhet": "STK"},
        "M-AE-0059": {"kapasitet": "44.8", "kapasitet_enhet": "TN"},
        "M-AE-0099": {"kapasitet": "", "kapasitet_enhet": ""}}, "STK")
    assert [(d["enhet"], d["antall"]) for d in k["kapasitet_tillatelser_deler"]] \
        == [("STK", 1), ("TN", 1)], "lokalitetens enhet først, så resten"
    assert k["kapasitet_tillatelser_uten"] == 1
    assert k["kapasitet_tillatelser_i_alt"] == 3
    assert k["kapasitet_tillatelser_antall"] == 1
    # Summen er fortsatt per enhet, aldri på tvers.
    assert k["kapasitet_tillatelser_deler"][1]["vist"] == \
        nettsted.visningsord.maalt("44.8", "TN")


def test_ingen_tillatelse_i_lokalitetens_enhet_er_ikke_ingen_tillatelser():
    """Før 04.11.2026 ga en lokalitet i tonn med bare stykk-tillatelser
    ingen linje i det hele tatt."""
    k = nettsted._tillatelsenes_kapasitet(
        {"M-TV-0014": {"kapasitet": "2000000", "kapasitet_enhet": "STK"}}, "TN")
    assert k["kapasitet_tillatelser"] == ""
    assert [d["enhet"] for d in k["kapasitet_tillatelser_deler"]] == ["STK"]


def test_siden_viser_alle_enhetene_og_sier_at_de_ikke_er_lagt_sammen():
    deler = [{"enhet": "STK", "vist": "2 500 000 stk.", "antall": 1},
             {"enhet": "TN", "vist": "44,8 tonn", "antall": 1}]
    html = " ".join(_side(kapasitet_tillatelser_deler=deler,
                          kapasitet_tillatelser_uten=1,
                          kapasitet_tillatelser_i_alt=3).split())
    assert "2 500 000 stk." in html and "44,8 tonn" in html
    assert html.count('data-felt="kapasitet_tillatelser"') == 2
    assert "Summert innenfor hver enhet, ikke på tvers." in html
    assert "uten oppgitt kapasitet" in html


# ---- kunngjøringene vises ikke før lisensen er belagt (rødt lag F12) -----

def test_kunngjoringene_vises_ikke_som_standard():
    """regjeringen.no har ingen dokumentert lisens (docs/LISENSKJEDE.md,
    04.11.2026). Kunngjøringene leses fortsatt, men visningen er stoppet."""
    assert nettsted.KUNNGJORINGER_VISES is False


_KUNNGJORT_2018 = {"7": {"farge": "rod", "sitat": "…ikke skal reduseres…",
                         "dato": "2017-10-30"}}


def test_celle_der_bare_kunngjoringen_sier_noe_er_ikke_vist_og_ikke_ikke_oppgitt(
        monkeypatch):
    """«Ikke oppgitt» ville sagt at ingen kilde nevner området, og
    kunngjøringen gjør det. MÅLT 04.11.2026: 19 av 65 celler."""
    from types import SimpleNamespace
    monkeypatch.setattr(nettsted.beslutning, "for_runde",
                        lambda aar: _KUNNGJORT_2018 if aar == "2018" else {})
    felles = SimpleNamespace(po_farger={}, runder=["2018-12-31"])
    rad = nettsted._fargerad("7", "2018", felles)
    assert rad["farge"] == nettsted.FARGE_IKKE_VIST == "ikke vist"
    assert rad["farge_felt"] == nettsted.FARGE_IKKE_VIST_FELT
    assert rad["lesemaate"] == "ikke_vist"
    assert rad["sitat"] == "" and rad["sitat_url"] == ""
    # En runde ingen nevner, er fortsatt «ikke oppgitt».
    tom = nettsted._fargerad("99", "2018", felles)
    assert tom["farge"] == nettsted.FARGE_MANGLER


def test_kunngjoringenes_sitater_og_tegnforklaring_er_borte(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(nettsted.beslutning, "for_runde",
                        lambda aar: _KUNNGJORT_2018 if aar == "2018" else {})
    monkeypatch.setattr(nettsted.beslutning, "url", lambda aar: "https://x/")
    felles = SimpleNamespace(po_farger={}, runder=["2018-12-31", "2024-12-31"])
    assert nettsted._rundeopplysninger("2018")["tegn"] == []
    assert nettsted._po_saerskilt("4", felles) == []
    monkeypatch.setattr(nettsted, "KUNNGJORINGER_VISES", True)
    assert nettsted._fargerad("7", "2018", felles)["lesemaate"] == "beslutning"


def test_omraadesiden_uten_kunngjoringer_har_verken_sitat_eller_regjeringen():
    html = _po(vis_kunngjoringer=False, har_ikke_vist=True,
               rundeopplysninger=[], saerskilt=[],
               runder=[{"aar": "2018", "farge": nettsted.FARGE_IKKE_VIST,
                        "farge_felt": nettsted.FARGE_IKKE_VIST_FELT,
                        "farge_klasse": "", "lesemaate": "ikke_vist",
                        "lesemaate_tekst": nettsted.LESEMAATE["ikke_vist"],
                        "sitat": "", "sitat_dato": "", "sitat_url": "",
                        "ellers": [], "forskrift": {}}])
    assert "regjeringen.no" not in html
    assert "Hva fargen betød i hver runde" not in html
    assert "i kunngjøringen</li>" not in html
    assert nettsted.LESEMAATE["ikke_vist"] + "</li>" in html


# ---- llms.txt og sitemap.xml sier det bygget er (R3, 04.11.2026) ----------

def test_llms_teller_selskapene_som_faar_side_ikke_alle_adressene(
        tmp_path, smaafelles, monkeypatch):
    """«499 selskaper» om 478 sider: tallet var adresser minus de kjente,
    og indekssidene kom med. Nå er det `selskapssider()`, som sitemapen
    bruker."""
    monkeypatch.setenv("HAVBRUK_BASEURL", "")
    tekst = nettsted.skriv_llms(tmp_path, smaafelles).read_text("utf-8")
    assert nettsted.selskapssider(smaafelles) == ["912345678"]
    assert "og 1\n> selskaper." in tekst
    assert "upaginert" not in tekst
    assert "delt i 1 sider" in tekst


def test_sitemap_har_endringssidene(tmp_path, smaafelles, monkeypatch):
    """R3: 0 av 2 301 adresser var under /endringer/, og ukesidene er
    laget for å siteres."""
    monkeypatch.setenv("HAVBRUK_BASEURL", "")
    uker = [{"slug": "2026-45"}, {"slug": "2026-44"}]
    tekst = nettsted.skriv_sitemap(tmp_path, smaafelles, uker).read_text("utf-8")
    assert "<loc>/endringer/</loc>" in tekst
    assert "<loc>/endringer/2026-45/</loc>" in tekst
    for k in nettsted.ENDRINGSTYPER:
        assert f"<loc>/endringer/2026-44/{k['id']}/</loc>" in tekst
    llms = nettsted.skriv_llms(tmp_path, smaafelles, uker).read_text("utf-8")
    assert "](/endringer/)" in llms and "2 uker" in llms


def _bygget(rot, lok=3, sel=2, lok_indeks=2, sel_indeks=1, endringer=()):
    for i in range(lok):
        (rot / "lokalitet" / str(10000 + i)).mkdir(parents=True)
        (rot / "lokalitet" / str(10000 + i) / "index.html").write_text("x")
    for i in range(sel):
        (rot / "selskap" / str(912345670 + i)).mkdir(parents=True)
        (rot / "selskap" / str(912345670 + i) / "index.html").write_text("x")
    for sti, n in (("lokalitet", lok_indeks), ("selskap", sel_indeks)):
        (rot / sti).mkdir(parents=True, exist_ok=True)
        (rot / sti / "index.html").write_text("x")
        for k in range(2, n + 1):
            (rot / sti / "side" / str(k)).mkdir(parents=True)
            (rot / sti / "side" / str(k) / "index.html").write_text("x")
    for e in endringer:
        (rot / "endringer" / e).mkdir(parents=True, exist_ok=True)
        (rot / "endringer" / e / "index.html").write_text("x")


def _llms(lok, sel, lok_sider, sel_sider, endringer=True):
    return (f"> som daterte snapshots. {lok} lokaliteter, 13\n"
            f"> produksjonsområder og {sel}\n> selskaper. Registrene …\n"
            f"- [Alle lokaliteter](/lokalitet/): alle {lok}\n  lokalitetene, "
            f"med nummer, delt i\n  {lok_sider} sider (/lokalitet/side/2/).\n"
            f"- [Alle innehavere](/selskap/): de {sel} innehaverne av minst\n"
            f"  én tillatelse, delt i {sel_sider} sider."
            + ("\n- [Endringer uke for uke](/endringer/)" if endringer else ""))


def test_porten_holder_llms_mot_sidene_paa_disk(tmp_path):
    import publiseringsvakt as vakt
    _bygget(tmp_path, endringer=("",))
    (tmp_path / "llms.txt").write_text(_llms(3, 2, 2, 1))
    assert vakt.llms_mot_bygget(tmp_path) == []
    # Feilen R3 fant, laget med vilje: 499 mot 478, og «upaginert».
    (tmp_path / "llms.txt").write_text(
        _llms(3, 5, 2, 1, endringer=False) + " flat, upaginert liste")
    funn = [f.utdrag for f in vakt.llms_mot_bygget(tmp_path)]
    assert "selskaper: fila sier 5, bygget har 2" in funn
    assert "«upaginert» om en liste som er delt i sider" in funn
    assert "/endringer/ er bygget, men står ikke i fila" in funn


def test_porten_krever_endringssidene_i_sitemapen(tmp_path):
    import publiseringsvakt as vakt
    _bygget(tmp_path, endringer=("", "2026-45", "2026-45/eierskap"))
    (tmp_path / "sitemap.xml").write_text(
        "<urlset><url><loc>https://kystloggen.no/endringer/</loc></url></urlset>")
    [f] = vakt.sitemap_mot_bygget(tmp_path)
    assert f.antall == 2 and "/endringer/2026-45/" in f.utdrag
    (tmp_path / "sitemap.xml").write_text(
        "<urlset>" + "".join(f"<url><loc>https://kystloggen.no{s}</loc></url>"
                             for s in ("/endringer/", "/endringer/2026-45/",
                                       "/endringer/2026-45/eierskap/"))
        + "</urlset>")
    assert vakt.sitemap_mot_bygget(tmp_path) == []


def test_lokalitetskildene_leses_av_paastandene_ogsaa():
    """Første bygg med kildeprøven i porten (04.11.2026): 710 sider viste
    «Fisk til stede» (biomasselaget) uten stripa, og `isBasedOn` manglet
    kilden. Påstandens egen herkomst er det som avgjør."""
    lok = {"paastander": {"fisk": {"herkomst": {"kilde": "biomasselag"},
                                   "nivaa": "oppgitt"},
                          "mtb_deler": [{"herkomst": {"kilde": "eierskap"}}]},
           "biolag": None, "lusegraf": None, "oppgitt_brreg": []}
    assert "biomasselag" in nettsted.lokalitetskilder(lok)
    assert nettsted.lokalitetskilder({"paastander": {}}) == nettsted.SIDENS_KILDER
    # Og beviset: snapshotet står med sum i «Bevis» også uten fiskedata.
    assert "biomasselag" in nettsted.lokalitetskilder(
        {"bevis": [{"kilde": "akvakultur"}, {"kilde": "biomasselag"}]})


# ---- forskriften som GA fargen, ikke nyeste forskrift (rødt lag F6) ------

def test_forskriften_finnes_av_utgivelsesdatoen():
    assert nettsted.forskrift_for_utgivelse(
        "2022-06-07T12:00:00+00:00")["id"] == "FOR-2022-06-07-972"
    assert nettsted.forskrift_for_utgivelse("2026-08-20")["id"] == \
        "FOR-2026-08-20-1764"
    assert nettsted.forskrift_for_utgivelse("1999-01-01") == {}
    assert nettsted.forskrift_for_utgivelse("") == {}


def test_cellen_lenker_til_forskriften_som_ga_fargen():
    """F6: «Kildene for fargen» lenket FOR-2026-08-20-1764 for 2022-fargen
    til PO 9, som den forskriften ikke nevner; den står i
    FOR-2022-06-07-972 § 3. Snapshotversjonen som satte fargen, bærer
    forskriftens dato."""
    from types import SimpleNamespace
    felles = SimpleNamespace(runder=["2022-12-31"], po_farger={"9": {"2022": {
        "farge": "gronn", "farge__lesemaate": "kapittelhjemmel",
        "farge__utgitt": "2022-06-07T12:00:00+00:00"}}})
    rad = nettsted._po_fargerader("9", felles)[0]
    assert rad["forskrift"]["id"] == "FOR-2022-06-07-972"
    assert nettsted.forskrift_for_runde("2022")["id"] == "FOR-2026-08-20-1764", \
        "nyeste forskrift som dekker runden er en annen"


def test_ikke_vist_celle_lenker_ikke_til_en_forskrift(monkeypatch):
    """En celle uten forskriftsfarge skal ikke oppgi en forskrift som kilde."""
    from types import SimpleNamespace
    monkeypatch.setattr(nettsted.beslutning, "for_runde",
                        lambda aar: {"7": {"farge": "rod", "sitat": "…",
                                           "dato": "2017-10-30"}})
    felles = SimpleNamespace(runder=["2018-12-31"], po_farger={})
    rad = nettsted._po_fargerader("7", felles)[0]
    assert rad["lesemaate"] == "ikke_vist" and rad["forskrift"] == {}


# ---- 2026: fargen fra forskriften, aldri fra kunngjøringen (økt 4e, 7) ----
#
# FOR-2026-08-20-1764 er et vedtak (åndsverkloven § 14) og ligger i
# arkivet. Kunngjøringen har ingen dokumentert lisens (LISENSKJEDE,
# merknad M). For 2026 skal den ikke bære noe, heller ikke den dagen
# `KUNNGJORINGER_VISES` blir True.

_KUNNGJORT_2026 = {"4": {"farge": "rod", "sitat": "…kunngjøringens ord…",
                         "dato": "2026-06-19"},
                   "9": {"farge": "gul", "sitat": "…kunngjøringens ord…",
                         "dato": "2026-06-19"}}
_FORSKRIFT_2026 = {"4": {"2026": {"farge": "gul", "farge__lesemaate": "ordrett",
                                  "farge__utgitt": "2026-08-20T12:00:00+00:00"}}}


def test_2026_hentes_fra_forskriften_selv_om_kunngjoringene_vises(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(nettsted, "KUNNGJORINGER_VISES", True)
    monkeypatch.setattr(nettsted.beslutning, "for_runde",
                        lambda aar: _KUNNGJORT_2026 if aar == "2026" else {})
    felles = SimpleNamespace(po_farger=_FORSKRIFT_2026, runder=["2026-12-31"])
    rad = nettsted._fargerad("4", "2026", felles)
    assert rad["lesemaate"] == "ordrett"
    assert rad["sitat"] == "" and rad["sitat_url"] == ""
    assert all(e.get("lesemaate") != "beslutning" for e in rad["ellers"]), \
        "kunngjøringen står ikke engang som «ellers»"
    # Der forskriften ikke nevner området, bærer kunngjøringen det heller ikke.
    assert nettsted._fargerad("9", "2026", felles)["farge"] == nettsted.FARGE_IKKE_VIST


def test_2026_har_verken_tegnforklaring_eller_saerskilt_fra_kunngjoringen(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(nettsted, "KUNNGJORINGER_VISES", True)
    monkeypatch.setattr(nettsted.beslutning, "saerskilt_for_runde",
                        lambda aar: {"4": {"sitat": "…", "dato": "2026-06-19"}})
    monkeypatch.setattr(nettsted.beslutning, "url", lambda aar: "https://x/")
    assert nettsted._rundeopplysninger("2026")["tegn"] == []
    felles = SimpleNamespace(po_farger={}, runder=["2026-12-31"])
    assert nettsted._po_saerskilt("4", felles) == []


def test_bare_2026_er_sperret_for_kunngjoringen():
    assert nettsted.KUNNGJORING_ALDRI == frozenset({"2026"})


_DATAREPO = Path(__file__).resolve().parent.parent.parent / "havbruk-radar-data" / "data"


def _kunngjoringstekstene(monkeypatch) -> list[str]:
    """Hver tekst `beslutning.py` kan hente ut av kunngjøringene, lest av
    kroppene i datarepoet ved siden av (conftest peker DATA_DIR på en tom
    mappe). Normalisert til enkle mellomrom."""
    import beslutning

    def tom_buffer():
        for f in vars(beslutning).values():
            if hasattr(f, "cache_clear"):
                f.cache_clear()
    monkeypatch.setattr(beslutning, "ARKIV", _DATAREPO / "arkiv" / "regjeringen-pressemeldinger")
    tom_buffer()
    ut = set()
    try:
        for r in beslutning.KROPPER:
            ut |= {d["sitat"] for d in beslutning.hent(r).values()}
            ut |= {d["sitat"] for d in beslutning.saerskilt(r).values()}
            for t in beslutning.tegnforklaring(r):
                ut |= {t.get("sitat", ""), t.get("avvik_sitat", "")}
    finally:
        tom_buffer()
    return sorted({" ".join(s.split()) for s in ut if len(s.strip()) >= 40})


@pytest.mark.skipif(
    not NETTSTED or not (_DATAREPO / "arkiv" / "regjeringen-pressemeldinger").is_dir(),
    reason="trenger et bygget nettsted (HAVBRUK_NETTSTED) og datarepoet ved "
           "siden av, for kunngjøringenes kropper")
def test_ingen_kunngjoringstekst_staar_i_det_publiserte(monkeypatch):
    from core.karantene import synlig_tekst
    tekster = _kunngjoringstekstene(monkeypatch)
    # MÅLT 08.11.2026: 17 tekster på minst 40 tegn fra de ni kroppene.
    assert len(tekster) >= 17, f"bare {len(tekster)} tekster: uttrekket virker ikke"
    funn = []
    for fil in sorted(Path(NETTSTED).rglob("*")):
        if fil.suffix not in (".html", ".xml", ".json", ".csv", ".txt"):
            continue
        raa = fil.read_bytes()
        innhold = " ".join((synlig_tekst(raa) if fil.suffix == ".html"
                            else raa.decode("utf-8", "replace")).split())
        funn += [(fil.relative_to(NETTSTED), s[:60]) for s in tekster if s in innhold]
    assert not funn, funn[:10]


@pytest.mark.skipif(not NETTSTED, reason="HAVBRUK_NETTSTED peker ikke på et bygget "
                    "nettsted — bygg med `python nettsted.py --alle --ut <mappe>` først")
def test_2026_cellene_i_bygget_har_forskriften_som_grunnlag():
    """Oversikten over områdene: hver 2026-celle med en farge sier «i
    forskriften», og ingen sier «i kunngjøringen»."""
    from core.karantene import synlig_tekst
    t = synlig_tekst((Path(NETTSTED) / "produksjonsomrade" / "index.html").read_bytes())
    celler = re.findall(r"\b2026 (grønn|gul|rød|ikke vist|ikke oppgitt) "
                        r"(i forskriften|i kunngjøringen|bare i kunngjøringen, som ikke vises"
                        r"|utledet|ikke oppgitt)", t)
    assert len(celler) == 13, celler
    for farge, grunnlag in celler:
        if farge in ("grønn", "gul", "rød"):
            assert grunnlag == "i forskriften", (farge, grunnlag)
        assert grunnlag != "i kunngjøringen"


def test_om_har_en_kort_blokk_om_hvem_som_staar_bak():
    """16b, 5: Heines tekst, ordrett, med navnet fra `om.forfatter`.
    Bilde bare hvis ~/kystloggen-utkast/16b/heine.jpg fantes; den gjorde
    ikke det, og det står ingen plassholder."""
    html = _om()
    flat = " ".join(html.split())
    # «Laget og drives» fra R1c (07.12.2026), Heines tekst.
    assert "Kystloggen er laget og drives av Heine Valø Nordbøe fra Trondheim." in flat
    assert ("Han studerer økonomi i USA og har jobbet på produksjonsgulvet i en "
            "fiskefabrikk, med slakting og skjæring.") in flat
    blokk = re.search(r'<div class="om-hvem">.*?</div>', html, re.S).group(0)
    assert "<img" not in blokk and "plassholder" not in blokk.lower()
    # Navnet står én gang i blokka, ikke i tillegg foran «Koden …».
    assert "Heine Valø Nordbøe. Koden" not in flat
    assert flat.index('id="hvem"') < flat.index("Kystloggen er laget") < flat.index(
        'id="innsamling"')


def test_om_har_setningen_fra_brief_under_tittelen():
    """16b, rettinger 6: setningen under tittelen er BRIEFs «Én setning»,
    ordrett, og det gamle mottoet står ikke på siden."""
    brief = (Path(nettsted.__file__).parent / "docs" / "design" / "BRIEF.md").read_text("utf-8")
    setning = " ".join(re.search(r"## Én setning\s+((?:> .*\n)+)", brief).group(1)
                       .replace(">", " ").split())
    assert setning == ("Kystloggen husker det registrene skriver over, og viser hvor ofte "
                       "anslagene treffer.")
    html = _om()
    losen = re.search(r'<p class="om-losen">(.*?)</p>', html, re.S).group(1)
    assert " ".join(losen.split()) == setning
    assert "Vi tar vare på før" not in html
