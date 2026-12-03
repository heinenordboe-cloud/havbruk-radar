"""Vakten på generert output, før noe publiseres.

`core/persondata.py` beskytter dataene to steder. Ingen av dem beskytter
en GENERATOR: en funksjon som leser et filtrert snapshot og skriver HTML
kan sette sammen felter på en måte ingen av filtrene ser.

Testene her er av to slag, og skillet er viktig:

  * De fleste prøver VAKTEN — at den fanger hver av de tre klassene, og
    at den ikke fyrer på det som er gjort rede for. De kjører uten data
    og uten nett, som resten av suiten.

  * `test_porten_kan_ikke_vaere_en_pytest_test` dokumenterer hvorfor
    selve PORTEN ikke ligger her. `conftest.py` peker `HAVBRUK_DATA_DIR`
    til en engangsmappe, så hvitelista er tom inne i suiten, og en port
    bygget på den ville felt hver publisering. Porten er en kommando:
    `python publiseringsvakt.py <mappe>`, exit 1 ved funn.

Den viktigste testen er `test_hvitelista_bygges_gjennom_doren`. Bygges
hvitelista med `pl.read_parquet()` i stedet for `snapshot._les()`,
inneholder den nøyaktig de orgnumrene og navnene vakten finnes for å
stoppe — og vakten godkjenner dem. Den feilen ville vært usynlig: en
grønn vakt over et utputt med persondata i.
"""

import os
import sys
from pathlib import Path

import polars as pl
import pathlib

import pytest

import publiseringsvakt as vakt
from core import persondata, snapshot
from core.contract import Observation


# ---- oppsett ----------------------------------------------------------

def _obs(entity_id, field, value, source="enhetsregisteret"):
    return Observation(
        entity_id=entity_id, entity_type="selskap", entity_name="",
        field=field, value=value, source=source, observed_at="2026-09-15",
    )


@pytest.fixture
def snapshotmappe(tmp_path, monkeypatch):
    """Et lite, ekte snapshot: ett AS og ett ENK.

    ENK-et SKRIVES til fila — det er poenget. Snapshots fra før
    22.08.2026 inneholder 34 av dem, og hele spørsmålet er om vakten
    leser gjennom døra som fjerner dem.
    """
    # Snapshotene i sin egen mappe, ADSKILT fra det som granskes. Deler
    # de rot, vil `_snapshotrammer()` forsøke å lese utputtet som om det
    # var en kilde — og en falsk .parquet der feller hvitelistebyggingen
    # i stedet for granskningen.
    rot = tmp_path / "raw"
    rot.mkdir()
    monkeypatch.setattr(snapshot, "RAW_DIR", rot)
    monkeypatch.setattr(vakt, "RAW_DIR", rot)

    rader = [
        _obs("912345678", "navn", "Nordlaks Oppdrett"),
        _obs("912345678", "organisasjonsform", "AS"),
        _obs("998877665", "navn", "Kari Nordmann"),
        _obs("998877665", "organisasjonsform", "ENK"),
    ]
    mappe = rot / "enhetsregisteret"
    mappe.mkdir(parents=True)
    pl.DataFrame([o.as_dict() for o in rader]).write_parquet(
        mappe / "2026-09-15.parquet")
    return rot


@pytest.fixture
def lister(snapshotmappe):
    return vakt.hviteliste()


def _side(kropp: str) -> str:
    return f"<html><body>{kropp}</body></html>"


# ---- hvitelista, og hvorfor veien betyr noe ---------------------------

def test_hvitelista_bygges_gjennom_doren(snapshotmappe, lister):
    """ENK-et står i FILA og skal IKKE stå i hvitelista.

    Dette er hele konstruksjonen. `snapshot._les()` kjører
    `fjern_personformer()`, så orgnummeret og navnet til ENK-et finnes
    ikke i lista — og et utputt som viser dem blir dermed et funn.

    Bygges lista med `pl.read_parquet()`, kommer begge med, og vakten
    godkjenner nøyaktig det den finnes for å stoppe.
    """
    orgnr, navn = lister
    assert "912345678" in orgnr, "AS-et skal være gjort rede for"
    assert "Nordlaks Oppdrett" in navn

    assert "998877665" not in orgnr, (
        "ENK-ets orgnummer står i parquet-fila. Er det i hvitelista, "
        "er lista bygget utenom snapshot._les() og vakten er blind."
    )
    assert "Kari Nordmann" not in navn

    # Kontrollen av kontrollen: fila inneholder dem faktisk.
    fil = snapshotmappe / "enhetsregisteret" / "2026-09-15.parquet"
    rå = pl.read_parquet(fil)
    assert "998877665" in rå["entity_id"].to_list()


# ---- prøve 1: ni-sifrede tall -----------------------------------------

def test_ukjent_orgnummer_felles(lister):
    """Et orgnummer som ikke kom gjennom døra har ingen proveniens."""
    orgnr, navn = lister
    funn = vakt.gransk_tekst(_side("<td>998877665</td>"), orgnr, navn)
    assert [f.slag for f in funn] == ["ukjent_orgnr"]


def test_kjent_orgnummer_slipper_gjennom(lister):
    """Prøven er en HVITELISTE. Et forbud mot \\b\\d{9}\\b ville felt hver
    side som viser ett eneste selskap — målt 15.09.2026: 1807 entity_id
    i enhetsregisteret, 2953 eier_orgnr i eierskap. Et forbud som må slås
    av for å publisere, blir slått av."""
    orgnr, navn = lister
    assert vakt.gransk_tekst(_side("<td>912345678</td>"), orgnr, navn) == []


def test_ni_siffer_som_ikke_er_orgnummer_felles_ogsaa(lister):
    """`aksjekapital` og `antall_aksjer` har ni siffer i 58 tilfeller uten
    å være orgnumre. De felles her, og det er riktig: vakten kan ikke
    vite at et ukjent nisiffer er ufarlig, og en generator som skriver
    tall den ikke kan gjøre rede for skal si fra."""
    orgnr, navn = lister
    funn = vakt.gransk_tekst(_side("<td>100000000</td>"), orgnr, navn)
    assert [f.slag for f in funn] == ["ukjent_orgnr"]


def test_desimaltall_er_ikke_et_orgnummer(lister):
    """MÅLT mot ekte utputt 15.09.2026.

    `oversikt.html` inneholder biomasse i kilo — «96697320.109» og
    «123456789.289». Med `\\b\\d{9}\\b` traff prøven heltallsdelen og meldte
    et orgnummer som ikke fantes: ett funn i den eneste genererte fila vi
    har, og det var falskt. En vakt som fyrer på hver biomasseverdi blir
    slått av."""
    orgnr, navn = lister
    for desimal in ("123456789.289", "96697320.109", "1234567890",
                    "12345678912"):
        assert vakt.gransk_tekst(_side(f"<td>{desimal}</td>"),
                                 orgnr, navn) == [], desimal


def test_ni_siffer_inntil_en_bokstav_er_ikke_et_orgnummer(lister):
    """#18, 09.11.2026: bygg.yml stoppet på `pagefind/pagefind-entry.json`,
    «ukjent_orgnr — …5786». Fila har ingen data fra oss, bare Pagefinds
    indekshash, `nb_` og ti heksadesimale tegn. Er ni av dem sifre på rad
    og det tiende en bokstav, var det ni siffer mellom en bokstav og
    understrek eller anførselstegn — omtrent 1 % av byggene.

    Et ord er ikke et tall. Tallet skal ikke stå inntil en bokstav eller
    et siffer på noen av sidene."""
    orgnr, navn = lister
    entry = ('{"version":"1.4.0","languages":{"nb":{"hash":"nb_a123455786",'
             '"wasm":"nb","page_count":2596}}}')
    assert vakt.gransk_tekst(entry, orgnr, navn,
                             fil="pagefind/pagefind-entry.json") == []
    for ord_ in ("nb_a123455786", "nb_123455786b", "x100000000",
                 "100000000æ", "Ø100000000"):
        assert vakt.NI_SIFFER.findall(ord_) == [], ord_


def test_ni_siffer_med_mellomrom_eller_tegnsetting_rundt_treffer(lister):
    """Den andre siden av prøven over: bokstavregelen skal ikke ta med seg
    orgnumre som står slik de faktisk skrives."""
    orgnr, navn = lister
    for tekst in ("100000000", " 100000000 ", "(100000000)", "«100000000»",
                  '"100000000"', "<td>100000000</td>", "orgnr:100000000;",
                  "/selskap/100000000/", "nb_100000000_", "100000000-"):
        assert vakt.NI_SIFFER.findall(tekst) == ["100000000"], tekst
    funn = vakt.gransk_tekst(_side("<td>nr. 100000000 (AS)</td>"), orgnr, navn)
    assert [f.slag for f in funn] == ["ukjent_orgnr"]


def test_orgnummer_som_desimaltall_er_et_kjent_hull(lister):
    """Prisen for testen over, skrevet ned framfor oppdaget senere.

    Et orgnummer formatert som «912345678.0» — ut av en pandas-runde —
    blir ikke sett. Ingen generator her gjør det i dag. Testen står som
    dokumentasjon av hullet, ikke som ønsket oppførsel: endres den, skal
    det være fordi noen har bestemt at hullet skal lukkes."""
    orgnr, navn = lister
    assert vakt.gransk_tekst(_side("<td>998877665.0</td>"), orgnr, navn) == []


def test_rapporten_er_ikke_selv_en_lekkasje(lister):
    """Vakten kjører i en byggejobb, og byggelogger i et offentlig repo
    er offentlige. En vakt som skriver det lekkede navnet eller nummeret
    til loggen har FLYTTET lekkasjen, ikke stoppet den — samme feil som
    changeloggen gjorde da kildefilteret kom uten lesefilteret.

    Fanget av verifiseringen mot en EKTE lekkasje 15.09.2026: første
    utkast forkortet navnet til 18 tegn, og et navn på 15 tegn gikk
    uavkortet i rapporten."""
    orgnr, navn = lister
    side = _side('<td>998877665</td><td class="eier">Kari Nordmann</td>')
    rapport = "\n".join(str(f) for f in vakt.gransk_tekst(side, orgnr, navn))

    assert "998877665" not in rapport
    assert "…7665" in rapport
    assert "Kari Nordmann" not in rapport
    assert "Kari" not in rapport and "Nordmann" not in rapport
    # ... men nok til å finne den igjen
    assert "«W W»" in rapport and "13 tegn" in rapport


# ---- prøve 2: organisasjonsform ---------------------------------------

def test_personform_felles(lister):
    orgnr, navn = lister
    funn = vakt.gransk_tekst(_side("<td>ENK</td>"), orgnr, navn)
    assert [f.slag for f in funn] == ["personform"]


def test_personform_leses_fra_persondata_ikke_skrevet_av(lister, monkeypatch):
    """Lista over hvem vi nekter å publisere om skal finnes ETT sted. To
    lister er to steder å glemme den ene."""
    orgnr, navn = lister
    monkeypatch.setattr(persondata, "PERSONFORMER", frozenset({"ENK", "ZZZ"}))
    funn = vakt.gransk_tekst(_side("<td>ZZZ</td>"), orgnr, navn)
    assert [f.slag for f in funn] == ["personform"], (
        "vakten har sin egen kopi av PERSONFORMER"
    )


def test_personform_fyrer_ikke_paa_ord_som_inneholder_koden(lister):
    """«ENKELTVEDTAK» og «Enkelt» er ikke organisasjonsformer. En vakt
    som fyrer på dem blir slått av."""
    orgnr, navn = lister
    for ufarlig in ("ENKELTVEDTAK", "Enkeltmannsforetakene", "SENKING"):
        side = _side(f"<p>{ufarlig}</p>")
        assert vakt.gransk_tekst(side, orgnr, navn) == [], ufarlig


# ---- prøve 2b: kodene som også betyr noe annet ------------------------
#
# Grensa flyttet til sektor 2300 16.09.2026, og DA kom inn i
# PERSONFORMER. «DA» er også dekar: 748 rader `kapasitet_enhet` i
# akvakultur og eierskap. Den brede prøven meldte fire funn på den ene
# ekte genererte fila vi har, og alle fire var falske.


def test_tvetydig_kode_feller_ikke_som_arealenhet(lister):
    """`kapasitet_enhet: DA` er dekar. En blokkerende vakt som fyrer på
    hver arealangivelse blir slått av — og da har den gjort skade."""
    orgnr, navn = lister
    side = _side('<td>kapasitet_enhet</td><td>DA</td>')
    assert vakt.gransk_tekst(side, orgnr, navn, tvetydige={"DA"}) == []


def test_tvetydig_kode_feller_i_organisasjonsform_sammenheng(lister):
    """Samme tre bokstaver, men noen har sagt hva de betyr. Da er det et
    funn — ordrett formen `oversikt.html` hadde 16.09.2026."""
    orgnr, navn = lister
    side = _side('{"felt": "organisasjonsform", "distinkte": 5, '
                 '"eksempler": ["AS", "DA", "KBO"]}')
    funn = vakt.gransk_tekst(side, orgnr, navn, tvetydige={"DA"})
    assert [f.slag for f in funn] == ["personform"]


def test_entydig_kode_feller_uten_sammenheng(lister):
    """ENK betyr ikke noe annet noe sted, og skal fortsatt felles som
    bart ord. Innstrammingen gjelder bare de målt tvetydige."""
    orgnr, navn = lister
    funn = vakt.gransk_tekst(_side("<td>ENK</td>"), orgnr, navn,
                             tvetydige={"DA"})
    assert [f.slag for f in funn] == ["personform"]


def test_tvetydighet_maales_av_dataene_ikke_skrives_av():
    """Lista over tvetydige koder er MÅLT mot snapshotene, ikke listet i
    vakten. En ny kilde som bruker `ANS` som enhetskode skal dempe
    prøven av seg selv — og en som slutter, skal skjerpe den igjen."""
    ramme = pl.DataFrame({
        "entity_id": ["1", "2", "3"],
        "field": ["kapasitet_enhet", persondata.FORM_FELT, "navn"],
        "value": ["DA", "ENK", "Testlaks AS"],
    })
    # DA er en lovlig verdi i et ANNET felt -> tvetydig.
    # ENK står i selve formfeltet -> det er ikke tvetydighet, det er et
    # snapshot som bærer en personform, og det er vaktens jobb å melde.
    assert vakt.tvetydige_koder([ramme]) == {"DA"}


# ---- prøve 3: navn i eierfelt -----------------------------------------

def test_ukjent_navn_i_eierfelt_felles(lister):
    orgnr, navn = lister
    side = _side('<td class="eier">Kari Nordmann</td>')
    funn = vakt.gransk_tekst(side, orgnr, navn)
    assert [f.slag for f in funn] == ["ukjent_navn"]


def test_kjent_navn_i_eierfelt_slipper_gjennom(lister):
    orgnr, navn = lister
    side = _side('<td class="eier">Nordlaks Oppdrett</td>')
    assert vakt.gransk_tekst(side, orgnr, navn) == []


def test_navneproven_ser_bare_det_generatoren_MERKER(lister):
    """En reell grense, og den står i modulens docstring.

    Skriver generatoren eiernavnet som løpende tekst uten merking, finner
    ikke prøven det. Alternativet — å gjette hva som er et navn — ville
    fyrt på hvert stedsnavn i datasettet, og en vakt som alltid fyrer
    blir slått av. Testen dokumenterer hullet framfor å late som det
    ikke finnes.
    """
    orgnr, navn = lister
    umerket = _side("<p>Anlegget drives av Kari Nordmann.</p>")
    assert vakt.gransk_tekst(umerket, orgnr, navn) == []


def test_html_escapet_navn_sammenlignes_avkodet(snapshotmappe, monkeypatch,
                                                tmp_path):
    """Hvitelista har `&`, HTML-en har `&amp;`, og det er samme navn.

    MÅLT 18.09.2026 på `data/nettsted`: `ukjent_navn` meldte 54 funn på
    ett eneste navn — et AS som ligger i hvitelista — fordi cellen ble
    sammenlignet escapet mot en uescapet liste. Alle 54 var falske, og en
    vakt som feiler feil blir slått av.
    """
    rader = [_obs("912345678", "navn", "Egil & Sønner")]
    mappe = snapshotmappe / "eierskap"
    mappe.mkdir(parents=True)
    pl.DataFrame([o.as_dict() for o in rader]).write_parquet(
        mappe / "2026-09-15.parquet")

    orgnr, navn = vakt.hviteliste()
    assert "Egil & Sønner" in navn

    side = _side('<td class="eier">Egil &amp; Sønner</td>')
    assert vakt.gransk_tekst(side, orgnr, navn) == []

    # Og kontrollen av kontrollen: et ANNET escapet navn felles fortsatt.
    ukjent = _side('<td class="eier">Kari &amp; Nordmann</td>')
    assert [f.slag for f in vakt.gransk_tekst(ukjent, orgnr, navn)] \
        == ["ukjent_navn"]


# ---- merkingen er FELTVOKABULARET, ikke en attributtliste --------------
#
# En felt-verdi-tabell kan ikke merkes med en statisk klasse: samme <td>
# bærer `siste_rapport` i én rad og `eier_navn` i neste. Merkingen er
# derfor `data-felt="<feltnavn>"`, og prøven leser den mot NAVNEFELT —
# samme regel `gransk_csv` har for en kolonneoverskrift.

def test_feltmerket_navn_utenfor_hvitelista_felles(lister):
    orgnr, navn = lister
    side = _side('<td data-felt="eier_navn">Kari Nordmann</td>')
    funn = vakt.gransk_tekst(side, orgnr, navn)
    assert [f.slag for f in funn] == ["ukjent_navn"]


def test_feltmerket_navn_i_hvitelista_slipper_gjennom(lister):
    orgnr, navn = lister
    side = _side('<td data-felt="eier_navn">Nordlaks Oppdrett</td>')
    assert vakt.gransk_tekst(side, orgnr, navn) == []


def test_merkingen_leses_mot_NAVNEFELT_og_ikke_mot_attributtnavnet(lister):
    """Det er FELTET som avgjør, ikke at cellen er merket.

    En `kapasitet`-celle med en navnelignende verdi er ikke et navn, og
    en vakt som fyrte på den ville fyrt på hver verdi i registertabellen
    — 29 merkede celler på én ekte side. Motsatt vei må et hvilket som
    helst felt i `NAVNEFELT` felles, også et vi ikke har tenkt på her:
    lista er ett sted, og prøven spør den.
    """
    orgnr, navn = lister
    fritt = _side('<td data-felt="kapasitet">Kari Nordmann</td>')
    assert vakt.gransk_tekst(fritt, orgnr, navn) == []

    for felt in vakt.NAVNEFELT:
        side = _side(f'<td data-felt="{felt}">Kari Nordmann</td>')
        assert [f.slag for f in vakt.gransk_tekst(side, orgnr, navn)] \
            == ["ukjent_navn"], f"{felt} står i NAVNEFELT og skal felles"


def test_feltmerket_organisasjonsform_felles_uten_tekstvinduet(lister):
    """`DA` er dekar i 748 rader, og felles ellers bare nær feltnavnet.

    Med merkingen trengs ikke vinduet: cellen SIER at feltet er
    organisasjonsform. Det er den samme skjerpingen `gransk_csv` fikk av
    kolonneoverskriften 16.09.
    """
    orgnr, navn = lister
    side = _side('<td data-felt="organisasjonsform">DA</td>')
    funn = vakt.gransk_tekst(side, orgnr, navn, tvetydige={"DA"})
    assert "personform" in [f.slag for f in funn]

    # Samme verdi i et annet felt er en arealenhet og skal ikke felle.
    areal = _side('<td data-felt="kapasitet_enhet">DA</td>')
    assert vakt.gransk_tekst(areal, orgnr, navn, tvetydige={"DA"}) == []


def test_feltmerket_sektorkode_felles_ogsaa(lister):
    orgnr, navn = lister
    side = _side('<td data-felt="institusjonell_sektorkode">2300</td>')
    assert "personform" in [
        f.slag for f in vakt.gransk_tekst(side, orgnr, navn)]


def test_feltmerket_tom_celle_er_ikke_et_funn(lister):
    """Fravær er ikke en verdi. En tom celle i endringstabellen betyr at
    feltet ikke fantes før — `_endringsrad()` skriver tom streng der."""
    orgnr, navn = lister
    side = _side('<td data-felt="eier_navn"></td>'
                 '<td data-felt="eier_navn">   </td>')
    assert vakt.gransk_tekst(side, orgnr, navn) == []
    assert vakt.felt_verdier(side) == []


def test_samme_feltmerkede_navn_i_mange_rader_gir_ETT_funn(lister):
    """En endringstabell kan bære samme navn i mange rader. Én funnrad
    per navn, med antallet — samme form som CSV-prøven, og av samme
    grunn: 764 like funn er en rapport ingen leser."""
    orgnr, navn = lister
    side = _side('<td data-felt="eier_navn">Kari Nordmann</td>' * 5)
    funn = vakt.gransk_tekst(side, orgnr, navn)
    assert len(funn) == 1
    assert funn[0].antall == 5


def test_dobbeltmerket_celle_meldes_en_gang(lister):
    """Bærer en celle både den gamle og den nye merkingen, er det ett
    navn og skal være én funnrad. To rader om samme navn i samme fil er
    støy, ikke informasjon."""
    orgnr, navn = lister
    side = _side('<td class="eier" data-felt="eier_navn">Kari Nordmann</td>')
    funn = vakt.gransk_tekst(side, orgnr, navn)
    assert [f.slag for f in funn] == ["ukjent_navn"]


# ---- uferdig tekst ----------------------------------------------------
#
# /om/ hadde en Gjenbruk-seksjon med «Utkast. [Heine skriver endelig
# tekst.]» synlig over en skisse av hva andre har lov til med dataene.
# Merket gjorde den ærlig og ikke mindre publisert.

def test_porten_feller_en_side_med_uferdigmarkor(tmp_path, snapshotmappe):
    """Gjennom `gransk()`, ikke bare gjennom prøvefunksjonen.

    Det er porten som skal falle. En prøve på `uferdig_tekst()` alene
    ville stått grønn den dagen kallet i `gransk()` forsvant — og det er
    nøyaktig den formen `nettsted._siste()` hadde mot hooken.
    """
    ut = tmp_path / "ut"
    ut.mkdir()
    (ut / "index.html").write_text(
        "<!doctype html><title>x</title>"
        "<p><strong>Utkast.</strong> [Heine skriver endelig tekst.]</p>",
        encoding="utf-8")

    funn = vakt.gransk(ut)

    assert [f.slag for f in funn] == ["uferdig", "uferdig"]
    assert {f.utdrag for f in funn} == {"«Utkast.»", "«[Heine»"}
    # Og porten faller: funnet kan ikke kvitteres ut.
    assert vakt.ukvittert(funn) == funn


# ---- ILA og PD: forbudt i utputtet fra 04.11.2026 -------------------------
#
# BarentsWatch v1 sluttet å følge Mattilsynet i desember 2024
# (MALING-NYE-KILDER, etterskriften 04.11.2026). Prøvene går gjennom
# `gransk()`, av samme grunn som `test_porten_feller_en_side_med_uferdigmarkor`.

def test_porten_feller_en_side_med_ila(tmp_path, snapshotmappe):
    ut = tmp_path / "ut"
    ut.mkdir()
    (ut / "index.html").write_text(
        "<!doctype html><title>x</title><p>27. mai 2024 ILA-flagg i "
        'BarentsWatch <span data-felt="har_ila">satt</span></p>',
        encoding="utf-8")

    funn = [f for f in vakt.gransk(ut) if f.slag == "sykdomsflagg"]

    assert len(funn) == 1 and funn[0].antall == 2
    assert vakt.ukvittert(funn) == funn, "kan ikke kvitteres ut"


def test_porten_feller_pd_i_et_regneark_i_en_pakke(tmp_path, snapshotmappe):
    """Nedlastingene er like publisert som sidene."""
    import io
    import zipfile
    ut = tmp_path / "ut"
    ut.mkdir()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("endringer.csv", "type,antall\nSykdom (ILA/PD),0\n")
    (ut / "uke.zip").write_bytes(buf.getvalue())

    funn = [f for f in vakt.gransk(ut) if f.slag == "sykdomsflagg"]

    assert [f.fil for f in funn] == ["uke.zip!/endringer.csv"]


def test_stedsnavnet_ila_og_ord_som_inneholder_bokstavene_er_rene():
    assert vakt.sykdomsflagg(
        "<p>Ila i Trondheim, PDF-fila, Pankow, pila, Spdal</p>", "x.html") == []


def test_sykdomsnavnene_fanges_i_alle_former():
    funn = vakt.sykdomsflagg("Infeksiøs lakseanemi og PANKREASSYKDOM", "x.html")
    assert funn and funn[0].antall == 2


def test_en_ferdig_side_gir_ingen_uferdigfunn(tmp_path, snapshotmappe):
    ut = tmp_path / "ut"
    ut.mkdir()
    (ut / "index.html").write_text(
        "<!doctype html><title>x</title><p>Ferdig tekst om et "
        "forskriftsutkast. Ingenting gjenstår.</p>", encoding="utf-8")
    assert vakt.gransk(ut) == []


def test_markoren_meldes_en_gang_med_antallet():
    """Fire «TODO» er ett problem, ikke fire funnrader."""
    funn = vakt.uferdig_tekst("TODO a TODO b TODO c TODO", "x.html")
    assert len(funn) == 1
    assert funn[0].antall == 4


def test_uferdigmarkor_i_csv_ogsaa():
    """En plassholder i en nedlastbar fil lever videre et annet sted.
    Samme begrunnelse som `gransk_csv`."""
    funn = vakt.uferdig_tekst("kolonne,verdi\nnavn,Lorem ipsum\n", "ukas.csv")
    assert [f.utdrag for f in funn] == ["«Lorem ipsum»"]


def test_stilarkets_egen_forklaring_feller_ikke_porten():
    """MÅLT 24.09.2026: ordet «utkast» står to steder i utputtet — i
    om/index.html, som er funnet vi vil ha, og i stil.css, som bærer
    kommentaren «ET UTKAST SKAL SE UT SOM ET UTKAST.» En versalblind
    prøve ville felt porten på vår egen forklaring, hver kjøring."""
    assert vakt.uferdig_tekst(
        "/* ET UTKAST SKAL SE UT SOM ET UTKAST. */", "stil.css") == []
    assert vakt.uferdig_tekst("et forskriftsutkast. her", "x") == []


def test_hver_markor_har_en_grunn_skrevet_ned():
    """Lista er ett sted, og den skal kunne leses uten å gjette.

    En markør som kommer til uten en linje om hvorfor, er neste
    generasjons «hvorfor feller porten på dette?» — og det spørsmålet
    besvares med en kvittering eller med at prøven slås av.
    """
    kilde = pathlib.Path(vakt.__file__).read_text(encoding="utf-8")
    hode = kilde.split("UFERDIGMARKORER = (")[0].rsplit(
        "# --------------------------------------------------- uferdig tekst", 1)[1]
    for markor in vakt.UFERDIGMARKORER:
        nokkel = markor.strip("[").split()[0].rstrip(".")
        assert nokkel in hode, f"{markor} står i lista uten en grunn over"


# ---- rå tidsstempler --------------------------------------------------

def test_porten_feller_et_raatt_tidsstempel_i_synlig_tekst(tmp_path,
                                                           snapshotmappe):
    ut = tmp_path / "ut"
    ut.mkdir()
    (ut / "index.html").write_text(
        "<!doctype html><title>x</title>"
        "<table><tr><td>2010-11-10T23:00:00Z</td></tr></table>",
        encoding="utf-8")
    funn = vakt.gransk(ut)
    assert [f.slag for f in funn] == ["raatt_tidsstempel"]
    assert vakt.ukvittert(funn) == funn


def test_maskinlesbare_tidspunkt_er_ikke_funn():
    """Atom-feeden SKAL ha `<updated>`, og et `datetime`-attributt er
    maskinlesbart av natur. Prøven leser bare det SYNLIGE."""
    assert vakt.raa_tidsstempler(
        "<updated>2026-09-21T00:00:00Z</updated>", "feed.xml") == []
    assert vakt.raa_tidsstempler(
        '<time datetime="2010-11-11T00:00:00+01:00">11. november</time>',
        "x.html") == []


def test_grensa_er_ikke_T22_eller_T23():
    """En kilde som skriver T12:34:56Z skal felles like høyt. En prøve
    som bare kjente dagens to kilder ville vært stille for den
    tredje — CLAUDE.md 1b-2."""
    funn = vakt.raa_tidsstempler("<p>2026-03-04T12:34:56Z</p>", "x.html")
    assert [f.slag for f in funn] == ["raatt_tidsstempel"]


def test_stemplet_meldes_en_gang_per_fil_med_antallet():
    funn = vakt.raa_tidsstempler(
        "<p>2010-11-10T23:00:00Z og 2011-01-01T23:00:00Z</p>", "x.html")
    assert len(funn) == 1
    assert funn[0].antall == 2


# ---- repo-stier og kontaktadresse -------------------------------------

def test_porten_feller_en_reposti_i_synlig_tekst(tmp_path, snapshotmappe):
    """«Se docs/APNE-SPORSMAL.md» sto som `<code>` på 1 782 sider. Stien
    peker på noe bare vi har, og den som følger den får ingenting."""
    ut = tmp_path / "ut"
    ut.mkdir()
    (ut / "index.html").write_text(
        "<!doctype html><title>x</title>"
        "<p>Se <code>docs/APNE-SPORSMAL.md</code>.</p>", encoding="utf-8")
    funn = vakt.gransk(ut)
    assert [f.slag for f in funn] == ["reposti"]


def test_en_ekte_adresse_er_ikke_en_reposti():
    """Prøven leser SYNLIG tekst. En `href` til /om/ er en adresse som
    svarer, og et filnavn i en attributt er ikke noe leseren ser."""
    assert vakt.repostier(
        '<a href="/om/#hva-vi-ikke-gjor">hva som bevisst ikke hentes</a>',
        "x.html") == []
    assert vakt.repostier("<p>Les mer om dekningen.</p>", "x") == []


def test_en_forseglet_kopi_nettstedet_serverer_er_ikke_en_reposti():
    """«Slik sjekker du oss» på havbruksfondets side navngir fila som
    ligger ved siden av siden (16b, rettinger 2). Bare navnene i registeret
    over kopiene slipper; et annet .md-navn, også ett som ligner, feller."""
    fil = "havbruksfondet-2026-forseglet-2026-11-09.md"
    assert vakt.repostier(f"<li><code>shasum -a 256 {fil}</code></li>", "x.html") == []
    assert vakt.repostier(f"<li>Stempelet: <code>{fil}.ots</code></li>", "x.html") == []
    for annen in ("havbruksfondet-2026-forseglet-2026-11-10.md", "README.md",
                  "docs/fasit/havbruksfondet-2026.md"):
        assert [f.slag for f in vakt.repostier(f"<p>{annen}</p>", "x.html")] == ["reposti"], annen


def test_vertsfilene_bygget_skriver_har_ingen_reposti(tmp_path, monkeypatch):
    """`_headers` slik bygget skriver den, gjennom de samme prøvene porten
    gir en tekstfil. FEILEN FRA 03.12.2026: regelen som gir lisensfila for
    kartgrunnlaget text/plain, nevner den ved navn, og porten stoppet
    bygget på «_headers: reposti». Enhetsprøvene var grønne; ingen av dem
    leste fila bygget skriver."""
    import nettsted
    nettsted.skriv_vertsfiler(tmp_path)
    hoder = (tmp_path / "_headers").read_text(encoding="utf-8")
    assert "/naturalearth-LICENSE.md" in hoder and "/fasiten/*.md" in hoder
    assert vakt._hygiene(hoder, "_headers") == []
    # Navnene vakten slipper, er filene nettstedet legger i rota.
    assert vakt.SERVERT_I_ROTA == {n for n in nettsted.GEOFILER if n.endswith(".md")}
    # Laget med vilje: en regel for en fil som ikke serveres, feller.
    med = hoder + "\n/docs/ARKITEKTUR.md\n  Content-Type: text/plain; charset=utf-8\n"
    assert [f.slag for f in vakt._hygiene(med, "_headers")] == ["reposti"]
    assert [f.slag for f in vakt.repostier("<p>naturalearth-LISENS.md</p>", "x.html")] == ["reposti"]
    # Og slik sto det da porten stoppet: uten navnet i vakten er fila et funn.
    monkeypatch.setattr(vakt, "SERVERT_I_ROTA", frozenset())
    funn = vakt._hygiene(hoder, "_headers")
    assert [(f.slag, f.utdrag) for f in funn] == [("reposti", "«naturalearth-LICENSE.md»")]


def test_produksjon_uten_kontaktadresse_feller_porten(tmp_path,
                                                      snapshotmappe):
    """En side som ber om rettelser uten å oppgi hvor, er verre enn en
    som ikke ber. På en forhåndsvisning ses det av den som ba om den."""
    ut = tmp_path / "ut"
    ut.mkdir()
    (ut / "index.html").write_text(
        "<!doctype html><title>x</title><p>" + vakt.UTEN_KONTAKT
        + " byggingen.</p>", encoding="utf-8")

    assert [f.slag for f in vakt.gransk(ut)] == []
    assert [f.slag for f in vakt.gransk(ut, produksjon=True)] == ["uten_kontakt"]


def test_produksjon_med_kontaktadresse_er_rent(tmp_path, snapshotmappe):
    ut = tmp_path / "ut"
    ut.mkdir()
    (ut / "index.html").write_text(
        "<!doctype html><title>x</title>"
        '<p><a href="mailto:noen@eksempel.no">noen@eksempel.no</a></p>',
        encoding="utf-8")
    assert vakt.gransk(ut, produksjon=True) == []


def test_analysesiden_for_unntaksvekst_feller_porten(tmp_path,
                                                    snapshotmappe):
    """docs/design/BRIEF.md, «Hva nettstedet viser»: siden er tatt ned
    10.10.2026. Finnes den i bygget, eller lenker noe til den, faller
    porten."""
    ut = tmp_path / "ut"
    ut.mkdir()
    (ut / "index.html").write_text(
        "<!doctype html><title>x</title><p>Forsiden.</p>", encoding="utf-8")
    assert vakt.gransk(ut) == []

    (ut / "sitemap.xml").write_text(
        "<urlset><url><loc>/analyse/unntaksvekst/</loc></url></urlset>",
        encoding="utf-8")
    assert [f.slag for f in vakt.gransk(ut)] == ["nedtatt"]

    (ut / "sitemap.xml").unlink()
    side = ut / "analyse" / "unntaksvekst" / "index.html"
    side.parent.mkdir(parents=True)
    side.write_text("<!doctype html><title>x</title><p>Analyse.</p>",
                    encoding="utf-8")
    assert [f.slag for f in vakt.gransk(ut)] == ["nedtatt"]


def test_analysesiden_bygges_ikke():
    """Byggingen kaller ikke `skriv_unntaksvekst()` — prøven over fanger
    det i porten, denne i suiten."""
    import ast
    import nettsted
    kilde = pathlib.Path(nettsted.__file__).read_text(encoding="utf-8")
    kall = {n.func.id for n in ast.walk(ast.parse(kilde))
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    assert "skriv_unntaksvekst" not in kall


def test_publiser_sender_produksjonsflagget_til_porten():
    """Prøven som binder de to filene: uten flagget ville
    produksjonsprøven aldri kjørt der den gjelder."""
    rot = pathlib.Path(vakt.__file__).parent
    kode = (rot / "publiser.py").read_text(encoding="utf-8")
    assert "kjor_porten(UT, args.produksjon)" in kode
    # Og byggene fra Actions er produksjonsbygg — se publiser_ci.py.
    ci = (rot / "publiser_ci.py").read_text(encoding="utf-8")
    assert "port(ut, produksjon=True)" in ci


def test_porten_faar_produksjonsflagget(monkeypatch, tmp_path):
    """Det tekstprøven over ikke kan se: at `kjor_porten()` faktisk gir
    flagget videre til `gransk()`."""
    import publiser
    sett = []
    monkeypatch.setattr(vakt, "gransk",
                        lambda ut, produksjon=False: sett.append(produksjon)
                        or [])
    monkeypatch.setattr(vakt, "kodeproveniens_ukjente", lambda: [])
    publiser.kjor_porten(tmp_path, True)
    publiser.kjor_porten(tmp_path, False)
    assert sett == [True, False]


# ---- filer vakten ikke kan lese ---------------------------------------

def test_ulesbar_fil_rapporteres_ikke_antas_trygg(tmp_path,
                                                 snapshotmappe):
    """En .parquet ved siden av sida er like publisert som HTML-en."""
    ut = tmp_path / "ut"
    ut.mkdir()
    (ut / "data.parquet").write_bytes(b"PAR1binaertsoppel")
    funn = vakt.gransk(ut)
    assert [f.slag for f in funn] == ["ugranska"]


def test_pinnet_binaerfil_slipper_gjennom(tmp_path, snapshotmappe):
    """Fonten er sett i én gang, og kvitteringen gjelder INNHOLDET."""
    ut = tmp_path / "ut"
    ut.mkdir()
    font = pathlib.Path(vakt.__file__).parent / "maler" / "newsreader.woff2"
    (ut / "newsreader.woff2").write_bytes(font.read_bytes())
    assert vakt.gransk(ut) == []


def test_endret_binaerfil_faller_tilbake_til_ugranska(tmp_path, snapshotmappe):
    """Nøkkelen er summen og ikke navnet. Byttes fonten ut — nytt
    subsett, en annen font med samme filnavn — er den ikke lenger fila
    som ble inspisert, og vakten sier fra."""
    ut = tmp_path / "ut"
    ut.mkdir()
    (ut / "newsreader.woff2").write_bytes(b"wOF2 noe annet enn fonten")
    funn = vakt.gransk(ut)
    assert [f.slag for f in funn] == ["ugranska"]


def test_hver_pinnet_sum_finnes_som_fil_i_maler(tmp_path):
    """Driftvakten. En pinning som ikke lenger svarer til noen fil er en
    kvittering for noe som ikke finnes — og da er den bare støy som
    skjuler at den ekte fila er ukvittert."""
    import hashlib
    # REKURSIVT. Fra 22.09.2026 ligger herofotografiet i `maler/bilde/`
    # og kartgeometrien i `maler/geo/`, og en `iterdir()` som bare så
    # toppnivået meldte tre pinnede summer som «uten fil» — altså
    # motsatt av hva prøven finnes for.
    maler = pathlib.Path(vakt.__file__).parent / "maler"
    paa_disk = {hashlib.sha256(f.read_bytes()).hexdigest()
                for f in maler.rglob("*") if f.is_file()}
    for sum_, hva in vakt.BINAERFILER.items():
        assert sum_ in paa_disk, f"pinnet sum uten fil i maler/: {hva}"


def test_ren_mappe_gir_ingen_funn(tmp_path, snapshotmappe):
    ut = tmp_path / "ut"
    ut.mkdir()
    (ut / "index.html").write_text(
        _side('<td class="eier">Nordlaks Oppdrett</td>'
              '<td>912345678</td><td>AS</td>'), encoding="utf-8")
    assert vakt.gransk(ut) == []


def test_alle_tre_klassene_fanges_i_samme_kjoring(tmp_path, snapshotmappe):
    ut = tmp_path / "ut"
    ut.mkdir()
    (ut / "lekk.html").write_text(
        _side('<td class="eier">Kari Nordmann</td>'
              '<td>998877665</td><td>ENK</td>'), encoding="utf-8")
    assert {f.slag for f in vakt.gransk(ut)} == {
        "ukjent_orgnr", "personform", "ukjent_navn"}


# ---- telleren som ikke feller -----------------------------------------

def test_personeksponert_krever_BÅDE_form_og_navn():
    """Navneprøven alene er verdiløs, og det er MÅLT.

    To-tre ord uten bedriftsord treffer 1278 av 1807 entiteter, hvorav
    1196 er AS — Brreg skriver navn i VERSALER, så «NORDLAKS OPPDRETT
    AS» og «HANSEN OG OLSEN DA» har samme form. Det er signalet fra
    organisasjonsformen som bærer, ikke navnet.

    `core/persondata.py` sa det på forhånd: å filtrere PÅ NAVNET er
    samme feil som ni-siffer-testen fra 16.08."""
    assert vakt.personeksponert("HANSEN OG OLSEN", "DA")
    assert vakt.personeksponert("BERG NILSEN", "ANS")

    # samme navneform, men et aksjeselskap: ikke eksponert
    assert not vakt.personeksponert("HANSEN OG OLSEN", "AS")
    assert not vakt.personeksponert("NORDLAKS OPPDRETT", "AS")
    # riktig form, men et navn som ikke navngir noen
    assert not vakt.personeksponert("NORDLAKS OPPDRETT HAVBRUK NORD", "DA")


def test_personeksponert_feller_ingenting():
    """Telleren er ikke koblet til noen av de tre prøvene.

    Den fanger ikke DA-en her — det gjør `personform`- og
    `ukjent_navn`-prøvene, hver av sin grunn. Telleren teller bare.

    `tvetydige={"DA"}` fordi det er det målte tilfellet: navnet står i
    en eier-celle og ikke i en organisasjonsform-sammenheng, så den
    smale prøven lar den stå. Navnet er med i hvitelista her, som det
    ville vært i et snapshot skrevet før 16.09.2026."""
    slag = {f.slag for f in vakt.gransk_tekst(
        _side('<td class="eier">HANSEN OG OLSEN DA</td>'),
        {"1"}, {"HANSEN OG OLSEN DA"}, tvetydige={"DA"})}
    assert slag == set()


def test_personeksponert_er_null_naar_doren_virker(snapshotmappe):
    """Fra 16.09.2026 skal telleren lese 0, og et tall over 0 betyr at
    noe kom inn utenom `snapshot._les()`.

    Snapshotet i fixturen har ett AS og ett ENK, og ENK-et forsvinner i
    døra. Ingen entitet med personform OG personnavn skal da stå igjen.
    """
    assert vakt.personeksponerte() == {}


# ---- CSV: kolonneoverskriften ER merkingen ---------------------------
#
# En .csv ved siden av sida er ikke mindre publisert enn HTML-en — den er
# verre, fordi den er laget for å lastes ned og leve videre. Fra
# 16.09.2026 ligger hele lusetallserien der, og vakten må se INN i den.


def _csv(*rader: str) -> str:
    return "\n".join(rader) + "\n"


def test_navn_i_navnekolonne_felles(lister):
    """Prøven som IKKE fantes før 16.09.2026.

    `ukjent_navn` leter etter en HTML-merking (`data-navn`,
    `class="eier"`), og en CSV har ingen. Målt på en konstruert fil: et
    navn i en `navn`-kolonne ga null funn. I en CSV er
    KOLONNEOVERSKRIFTEN merkingen — generatorens egen, fra det samme
    feltvokabularet."""
    orgnr, navn = lister
    tekst = _csv("navn,kommune", "Kari Nordmann,BODØ")
    funn = vakt.gransk_csv(tekst, orgnr, navn, "x.csv")
    assert [f.slag for f in funn] == ["ukjent_navn"]
    assert "Kari" not in str(funn[0]) and "Nordmann" not in str(funn[0])


def test_kjent_navn_i_navnekolonne_felles_ikke(lister):
    orgnr, navn = lister
    tekst = _csv("navn,kommune", "Testlaks AS,BODØ")
    assert vakt.gransk_csv(tekst, orgnr, navn | {"Testlaks AS"}, "x.csv") == []


def test_orgnummer_i_csv_celle_felles(lister):
    """MÅLT retting 16.09.2026.

    `NI_SIFFER` krever at tallet ikke har komma på noen av sidene —
    regelen ble satt for HTML, der et komma betyr desimaltall. I en CSV
    er kommaet DELIMITEREN, så `999888777,Kari` ga null funn. Et
    orgnummer i en CSV-kolonne var usynlig for vakten, i nøyaktig den
    filtypen som er laget for å lastes ned."""
    orgnr, navn = lister
    tekst = _csv("orgnr,navn", "999888777,Testlaks AS")
    funn = vakt.gransk_csv(tekst, orgnr, navn | {"Testlaks AS"}, "x.csv")
    assert [f.slag for f in funn] == ["ukjent_orgnr"]
    assert funn[0].utdrag == "…8777"


def test_desimaltall_i_csv_celle_felles_ikke(lister):
    """Og den andre halvdelen: rettingen skal ikke gjeninnføre den
    falske alarmen den erstattet. «96697320.109» er biomasse i kilo."""
    orgnr, navn = lister
    tekst = _csv("loknr,biomasse", "31397,96697320.109")
    assert vakt.gransk_csv(tekst, orgnr, navn, "x.csv") == []


def test_personform_leses_av_kolonnen_og_ikke_av_teksten(lister):
    """I en CSV ligger overskriften en hel rad fra verdien, og
    nabokolonnen ett tegn unna. Tekstvinduet HTML-prøven bruker treffer
    derfor feil i begge retninger.

    `kapasitet_enhet: DA` er dekar. `organisasjonsform: ENK` er en
    person."""
    orgnr, navn = lister
    tekst = _csv("organisasjonsform,kapasitet_enhet",
                 "AS,DA")
    assert vakt.gransk_csv(tekst, orgnr, navn, "x.csv") == []

    tekst = _csv("organisasjonsform,kapasitet_enhet", "ENK,DA")
    funn = vakt.gransk_csv(tekst, orgnr, navn, "x.csv")
    assert [f.slag for f in funn] == ["personform"]
    assert funn[0].utdrag == "['ENK']"


def test_personform_i_en_DA_kolonne_felles(lister):
    """Og DA felles når den står i formkolonnen, der den betyr «delt
    ansvar» og ikke dekar."""
    orgnr, navn = lister
    funn = vakt.gransk_csv(_csv("organisasjonsform", "DA"), orgnr, navn, "x.csv")
    assert [f.slag for f in funn] == ["personform"]


def test_sektorkolonnen_felles_ogsaa(lister):
    """Det andre leddet i personprøven virker også i en CSV. En form
    ingen har ført opp stoppes av sektoren — se core/persondata.py."""
    orgnr, navn = lister
    tekst = _csv("organisasjonsform,institusjonell_sektorkode", "ZZZ,2300")
    funn = vakt.gransk_csv(tekst, orgnr, navn, "x.csv")
    assert [f.slag for f in funn] == ["personform"]


def test_kommentarhodet_granskes_som_tekst(lister):
    """Vår egen CSV bærer attribusjonen i `#`-linjer. En annen
    generators kan bære hva som helst."""
    orgnr, navn = lister
    tekst = _csv("# organisasjonsform ENK", "dato,verdi", "2026-01-01,1")
    funn = vakt.gransk_csv(tekst, orgnr, navn, "x.csv")
    assert [f.slag for f in funn] == ["personform"]


def test_samme_navn_i_mange_rader_gir_ETT_funn(lister):
    """En CSV med 764 rader kan bære samme navn i hver. 764 like funn er
    en rapport ingen leser."""
    orgnr, navn = lister
    tekst = _csv("navn", *["Kari Nordmann"] * 50)
    funn = vakt.gransk_csv(tekst, orgnr, navn, "x.csv")
    assert len(funn) == 1 and funn[0].antall == 50


def test_tsv_avgrenses_av_tabulator_og_ikke_av_komma(tmp_path, lister,
                                                     monkeypatch):
    """MÅLT feil 17.09.2026, i vaktens EGEN dekningspåstand.

    `KOLONNETYPER` var et sett med `.csv` og `.tsv`, og `csv.reader`
    brukte standardavgrenseren — komma — for begge. Hele overskriftsrada
    i en TSV ble da ÉN kolonne som het `navn\tkommune`, som ikke står i
    NAVNEFELT, og et navn i navnekolonnen var usynlig.

    Vakten sa at den dekket `.tsv`. Den gjorde det ikke."""
    orgnr, navn = lister
    monkeypatch.setattr(vakt, "hviteliste", lambda mappe=None: (orgnr, navn))
    monkeypatch.setattr(vakt, "_snapshotrammer", lambda: iter(()))
    (tmp_path / "serie.tsv").write_text(
        "navn\tkommune\nKari Nordmann\tBODØ\n", encoding="utf-8")

    funn = [f for f in vakt.gransk(tmp_path) if f.fil == "serie.tsv"]
    assert [f.slag for f in funn] == ["ukjent_navn"]


def test_avgrenseren_staar_sammen_med_filtypen():
    """Ikke gjettet, ikke sniffet. En avgrenser som utledes av innholdet
    kan utledes feil av en fil med ett komma i et navn."""
    assert vakt.KOLONNETYPER == {".csv": ",", ".tsv": "\t"}


def test_gransk_dispatcher_csv_til_kolonneproven(tmp_path, lister, monkeypatch):
    """Hele veien: `gransk()` skal velge kolonneprøven for .csv.

    Uten dispatchen ville CSV-en gått gjennom tekstprøvene, og navnet i
    navnekolonnen vært usynlig."""
    orgnr, navn = lister
    monkeypatch.setattr(vakt, "hviteliste", lambda mappe=None: (orgnr, navn))
    monkeypatch.setattr(vakt, "_snapshotrammer", lambda: iter(()))
    (tmp_path / "serie.csv").write_text(
        _csv("navn,verdi", "Kari Nordmann,1"), encoding="utf-8")

    funn = [f for f in vakt.gransk(tmp_path) if f.fil == "serie.csv"]
    assert [f.slag for f in funn] == ["ukjent_navn"]


# ---- porten hører IKKE hjemme her, og det er målt --------------------

def test_porten_kan_ikke_vaere_en_pytest_test():
    """Suiten er med VILJE blind for ekte data. Porten kan ikke være det.

    `tests/conftest.py` setter `HAVBRUK_DATA_DIR` til en engangsmappe før
    pytest importerer noen testmodul — sikkerhetsnettet som gjør det
    umulig for en test å skrive til datarepoet. Følgen er at `RAW_DIR`
    er TOM inne i suiten.

    Et forsøk på å legge porten her ble kjørt 15.09.2026 mot ekte
    `oversikt.html`: hvitelista ble bygget av en tom mappe, og hvert
    eneste orgnummer i fila meldte seg som `ukjent_orgnr`. Porten var
    ikke streng — den var blind, og ville felt hver publisering.

    De to kravene er uforenlige, og begge er riktige:

      * suiten skal ALDRI kunne lese eller skrive ekte data
      * porten skal ALLTID lese ekte data

    Derfor er porten en kommando og ikke en test:

        python publiseringsvakt.py <mappe>     # exit 1 ved funn

    Denne testen står som en sperre mot at noen legger den inn igjen.
    """
    import tests.conftest as conftest

    assert conftest._TEST_DATA_DIR, "conftest skal peke bort fra ekte data"
    assert os.environ["HAVBRUK_DATA_DIR"] == conftest._TEST_DATA_DIR

    # ... og konsekvensen, målt her og ikke antatt:
    orgnr, navn = vakt.hviteliste()
    assert not orgnr and not navn, (
        "hvitelista er ikke tom inne i suiten. Da har conftest sluttet å "
        "isolere, eller vakten leser utenom RAW_DIR — begge deler skal "
        "undersøkes før porten flyttes hit."
    )


def test_kommandolinja_returnerer_1_ved_funn(tmp_path, snapshotmappe, capsys):
    """Exit-koden ER porten. En byggejobb stopper på den."""
    ut = tmp_path / "ut"
    ut.mkdir()
    (ut / "lekk.html").write_text(
        _side('<td>998877665</td><td>ENK</td>'), encoding="utf-8")

    monkey = pytest.MonkeyPatch()
    monkey.setattr(sys, "argv", ["publiseringsvakt.py", str(ut)])
    try:
        assert vakt.main() == 1
    finally:
        monkey.undo()
    assert "PUBLISERING STOPPET" in capsys.readouterr().out


def test_kommandolinja_returnerer_0_paa_rent_utputt(tmp_path, snapshotmappe):
    ut = tmp_path / "ut"
    ut.mkdir()
    (ut / "ok.html").write_text(
        _side('<td>912345678</td><td>AS</td>'), encoding="utf-8")

    monkey = pytest.MonkeyPatch()
    monkey.setattr(sys, "argv", ["publiseringsvakt.py", str(ut)])
    try:
        assert vakt.main() == 0
    finally:
        monkey.undo()


# ---- regelen: hvilke datoer hvitelista leser ---------------------------
#
# Erklært av KILDEN (`Source.partisjonering`), ikke valgt av vakten.
# Fram til 19.09.2026 leste hvitelista nyeste dato for alle kilder, og
# det ga 961 av 1030 portfunn: generatoren leser alle 21 årgangene av
# `eierskap_historikk`, hvitelista bare 2026-fila.


def _flerdato(rot, kilde, datoer_og_navn, partisjonering="verden"):
    """Skriver ett snapshot per (dato, navn) og erklærer partisjonen."""
    from core.contract import Source

    mappe = rot / kilde
    mappe.mkdir(parents=True, exist_ok=True)
    for dato, navn in datoer_og_navn:
        rader = [Observation(
            entity_id="912345678", entity_type="selskap", entity_name="",
            field="navn", value=navn, source=kilde, observed_at=dato,
            fetched_at=f"{dato}T10:00:00+00:00")]
        pl.DataFrame([o.as_dict() for o in rader]).write_parquet(
            mappe / f"{dato}.parquet")

    class Kilden(Source):
        name = kilde
    Kilden.partisjonering = partisjonering
    return Kilden()


def test_verden_kilde_leses_over_ALLE_datoer(tmp_path, monkeypatch):
    """21 årganger er 21 tidsrom som gjelder samtidig, ikke 20 utdaterte."""
    rot = tmp_path / "raw"
    rot.mkdir()
    monkeypatch.setattr(snapshot, "RAW_DIR", rot)
    monkeypatch.setattr(vakt, "RAW_DIR", rot)
    kilde = _flerdato(rot, "historikk", [("2009-12-31", "Gammelt Navn AS"),
                                         ("2026-12-31", "Nytt Navn AS")])
    monkeypatch.setattr(vakt, "_erklaeringene",
                        lambda: ({"historikk": "verden"}, {"historikk": kilde}))

    _orgnr, navn = vakt.hviteliste()
    assert {"Gammelt Navn AS", "Nytt Navn AS"} <= navn


def test_henting_kilde_leses_bare_paa_NYESTE_dato(tmp_path, monkeypatch):
    """Forrige ukes uttrekk er utdatert, ikke et annet tidsrom. Et navn
    som forsvant ut av registeret skal ikke være gjort rede for."""
    rot = tmp_path / "raw"
    rot.mkdir()
    monkeypatch.setattr(snapshot, "RAW_DIR", rot)
    monkeypatch.setattr(vakt, "RAW_DIR", rot)
    kilde = _flerdato(rot, "register", [("2026-09-07", "Forsvant AS"),
                                        ("2026-09-14", "Finnes AS")],
                      partisjonering="henting")
    monkeypatch.setattr(vakt, "_erklaeringene",
                        lambda: ({"register": "henting"}, {"register": kilde}))

    _orgnr, navn = vakt.hviteliste()
    assert "Finnes AS" in navn
    assert "Forsvant AS" not in navn


def test_uerklaert_kilde_leses_som_den_STRENGESTE(tmp_path, monkeypatch):
    """«Vet ikke» gir nyeste dato alene — og et eget funn, se
    `test_uerklaert_partisjon_er_et_funn`."""
    rot = tmp_path / "raw"
    rot.mkdir()
    monkeypatch.setattr(snapshot, "RAW_DIR", rot)
    monkeypatch.setattr(vakt, "RAW_DIR", rot)
    kilde = _flerdato(rot, "taus", [("2026-09-07", "Gammel AS"),
                                    ("2026-09-14", "Ny AS")],
                      partisjonering="")
    monkeypatch.setattr(vakt, "_erklaeringene",
                        lambda: ({"taus": ""}, {"taus": kilde}))

    _orgnr, navn = vakt.hviteliste()
    assert "Gammel AS" not in navn


def test_datoene_er_regelen_paa_ett_sted(tmp_path, monkeypatch):
    """Regelen er én funksjon, og den svarer på alle tre tilstandene.

    To steder som skal si det samme om hvilke datoer som leses, er formen
    F6 og F7 hadde — derfor spør både `_snapshotrammer()` og enhver
    framtidig leser denne."""
    rot = tmp_path / "raw"
    rot.mkdir()
    monkeypatch.setattr(snapshot, "RAW_DIR", rot)
    monkeypatch.setattr(vakt, "RAW_DIR", rot)
    _flerdato(rot, "kilde", [("2009-12-31", "A"), ("2026-12-31", "B")])

    assert vakt._datoene("kilde", "verden") == ["2009-12-31", "2026-12-31"]
    assert vakt._datoene("kilde", "henting") == ["2026-12-31"]
    assert vakt._datoene("kilde", "") == ["2026-12-31"]
    assert vakt._datoene("finnes_ikke", "verden") == []
    assert vakt._datoene("finnes_ikke", "henting") == []


# ---- kildens eget tillegg til døra -------------------------------------

def test_kildens_eget_filter_holdes_UTE_av_hvitelista(tmp_path, monkeypatch):
    """`fjern_egne_personer()` er tillegget for det døra ikke ser.

    MÅLT: døra fjerner 0 av 36 360 rader fra eierskap_historikk, fordi
    kilden skriver 0 `organisasjonsform` og 0 sektorkode. Uten tillegget
    ville hvitelista GJORT REDE FOR mottakerne i stedet for å filtrere
    dem — stillhet kjøpt for sikkerhet, og porten ville sagt grønt."""
    from core.contract import Source

    rot = tmp_path / "raw"
    rot.mkdir()
    monkeypatch.setattr(snapshot, "RAW_DIR", rot)
    monkeypatch.setattr(vakt, "RAW_DIR", rot)
    _flerdato(rot, "historikk", [("2009-12-31", "Hansen og Olsen DA")])

    class MedTillegg(Source):
        name = "historikk"
        partisjonering = "verden"

        def fjern_egne_personer(self, frame):
            return frame.filter(pl.col("value") != "Hansen og Olsen DA")

    kilde = MedTillegg()
    monkeypatch.setattr(vakt, "_erklaeringene",
                        lambda: ({"historikk": "verden"}, {"historikk": kilde}))

    _orgnr, navn = vakt.hviteliste()
    assert "Hansen og Olsen DA" not in navn, (
        "kilden filtrerte raden, og hvitelista gjorde likevel rede for navnet")


def test_et_tillegg_som_LEGGER_TIL_rader_felles(tmp_path, monkeypatch):
    """Hooken er et tillegg til døra og kan bare fjerne. En hviteliste
    bygget av flere rader enn dataene har, gjør rede for noe som ikke er
    der."""
    from core.contract import Source

    rot = tmp_path / "raw"
    rot.mkdir()
    monkeypatch.setattr(snapshot, "RAW_DIR", rot)
    monkeypatch.setattr(vakt, "RAW_DIR", rot)
    _flerdato(rot, "historikk", [("2009-12-31", "Noe AS")])

    class Legger(Source):
        name = "historikk"
        partisjonering = "verden"

        def fjern_egne_personer(self, frame):
            return pl.concat([frame, frame])

    kilde = Legger()
    monkeypatch.setattr(vakt, "_erklaeringene",
                        lambda: ({"historikk": "verden"}, {"historikk": kilde}))

    with pytest.raises(ValueError, match="filtrere, ikke legge til"):
        vakt.hviteliste()


# ---- grunnlaget: stemmer erklæringen med dataene? ---------------------
#
# Den viktigste prøven i denne fila, fordi den er den ENESTE som kan
# felle den stille feilretningen. En «verden»-kilde som erklærer seg
# «henting» gir støyende funn; en «henting»-kilde som erklærer seg
# «verden» gir en for stor hviteliste, og da PASSERER et navn som
# forsvant ut av registeret for et år siden.


def _medavvik(rot, kilde, par):
    """Snapshots med styrt avvik: (observed_at, fetched_at-dato)."""
    mappe = rot / kilde
    mappe.mkdir(parents=True, exist_ok=True)
    for observed, hentet in par:
        rader = [Observation(
            entity_id="912345678", entity_type="selskap", entity_name="",
            field="navn", value="Noe AS", source=kilde,
            observed_at=observed, fetched_at=f"{hentet}T10:00:00+00:00")]
        pl.DataFrame([o.as_dict() for o in rader]).write_parquet(
            mappe / f"{observed}.parquet")


@pytest.fixture
def grunnlag(tmp_path, monkeypatch):
    rot = tmp_path / "raw"
    rot.mkdir()
    monkeypatch.setattr(snapshot, "RAW_DIR", rot)
    monkeypatch.setattr(vakt, "RAW_DIR", rot)
    return rot


def test_henting_som_er_verden_felles(grunnlag, monkeypatch):
    """Den STØYENDE retningen. Ett snapshot som gjelder for et annet
    tidsrom enn hentingen motsier «henting» — ingen terskel trengs, for
    påstanden er at de ALLTID faller sammen."""
    _medavvik(grunnlag, "kilde", [("2026-09-14", "2026-09-14"),
                                  ("2012-01-02", "2026-09-14")])
    monkeypatch.setattr(vakt, "_erklaeringene",
                        lambda: ({"kilde": "henting"}, {}))

    funn = vakt.grunnlagsfunn()
    assert [f.slag for f in funn] == ["feilerklaert_partisjon"]
    assert "erklært «henting»" in funn[0].utdrag


def test_verden_som_er_henting_felles(grunnlag, monkeypatch):
    """DEN STILLE RETNINGEN, og grunnen til at prøven finnes.

    Alle snapshots datert dagen de ble hentet — da er «verden» en påstand
    dataene ikke bærer, og hvitelista ville gjort rede for hvert navn
    kilden noensinne har hatt."""
    _medavvik(grunnlag, "kilde", [("2026-09-07", "2026-09-07"),
                                  ("2026-09-14", "2026-09-14")])
    monkeypatch.setattr(vakt, "_erklaeringene",
                        lambda: ({"kilde": "verden"}, {}))

    funn = vakt.grunnlagsfunn()
    assert [f.slag for f in funn] == ["feilerklaert_partisjon"]
    assert "erklært «verden»" in funn[0].utdrag


def test_ETT_snapshot_kan_ikke_motbevise_verden(grunnlag, monkeypatch):
    """Med ett snapshot er 0 dagers avvik uinformativt: en kilde hentet
    samme dag som tidsrommet den gjelder for ser ut som en henting-kilde,
    og det er fravær av grunnlag — ikke en feil erklæring. En vakt som
    feller på det, feller en ny kilde på dens første kjøring."""
    _medavvik(grunnlag, "kilde", [("2026-09-14", "2026-09-14")])
    monkeypatch.setattr(vakt, "_erklaeringene",
                        lambda: ({"kilde": "verden"}, {}))

    assert vakt.grunnlagsfunn() == []


def test_snapshot_uten_fetched_at_feller_ingenting(grunnlag, monkeypatch):
    """Snapshots skrevet før `fetched_at` fantes kan ikke måles. Fravær
    av et tidsstempel er ikke en feil erklæring — enhetsregisteret har
    ett slikt snapshot (2026-08-16), og det skal ikke felle noe."""
    mappe = grunnlag / "kilde"
    mappe.mkdir(parents=True)
    rader = [Observation(entity_id="912345678", entity_type="selskap",
                         entity_name="", field="navn", value="Noe AS",
                         source="kilde", observed_at="2026-09-14")]
    pl.DataFrame([o.as_dict() for o in rader]).write_parquet(
        mappe / "2026-09-14.parquet")
    monkeypatch.setattr(vakt, "_erklaeringene",
                        lambda: ({"kilde": "henting"}, {}))

    assert vakt.grunnlagsfunn() == []


def test_uerklaert_partisjon_er_et_funn(grunnlag, monkeypatch):
    """Stillhet skal ikke belønnes. En ny kilde som glemmer erklæringen
    stopper publiseringen, akkurat som en UBELAGT attribusjon gjør."""
    _medavvik(grunnlag, "kilde", [("2026-09-14", "2026-09-14")])
    monkeypatch.setattr(vakt, "_erklaeringene", lambda: ({"kilde": ""}, {}))

    funn = vakt.grunnlagsfunn()
    assert [f.slag for f in funn] == ["ukjent_partisjon"]


def test_mappe_uten_kilde_er_ogsaa_ukjent_partisjon(grunnlag, monkeypatch):
    """En mappe i data/raw/ som ingen kilde skriver under kan ikke svare
    på spørsmålet i det hele tatt. Samme form som en attribusjon uten
    kilde: det er ingen som har gått god for noe."""
    _medavvik(grunnlag, "foreldrelos", [("2026-09-14", "2026-09-14")])
    monkeypatch.setattr(vakt, "_erklaeringene", lambda: ({}, {}))

    funn = vakt.grunnlagsfunn()
    assert [f.slag for f in funn] == ["ukjent_partisjon"]
    assert "ingen kilde" in funn[0].utdrag


def test_riktig_erklaering_gir_ingen_grunnlagsfunn(grunnlag, monkeypatch):
    _medavvik(grunnlag, "verden_kilde", [("2012-01-02", "2026-09-14"),
                                         ("2026-08-17", "2026-09-14")])
    _medavvik(grunnlag, "henting_kilde", [("2026-09-07", "2026-09-07"),
                                          ("2026-09-14", "2026-09-14")])
    monkeypatch.setattr(vakt, "_erklaeringene",
                        lambda: ({"verden_kilde": "verden",
                                  "henting_kilde": "henting"}, {}))

    assert vakt.grunnlagsfunn() == []


def test_gransk_tar_grunnlagsfunnene_med(tmp_path, grunnlag, monkeypatch):
    """Exit-koden skal dekke begge: en hviteliste bygget på en feil
    erklæring gjør rede for noe den ikke har sett, og et grønt bygg på
    den er verre enn et rødt."""
    _medavvik(grunnlag, "kilde", [("2026-09-07", "2026-09-07"),
                                  ("2026-09-14", "2026-09-14")])
    monkeypatch.setattr(vakt, "_erklaeringene",
                        lambda: ({"kilde": "verden"}, {}))

    ut = tmp_path / "ut"
    ut.mkdir()
    (ut / "ren.html").write_text("<p>ingenting</p>", encoding="utf-8")

    funn = vakt.gransk(ut)
    assert [f.slag for f in funn] == ["feilerklaert_partisjon"]


# ---- kvitteringene -----------------------------------------------------
#
# En kvittering er en PÅSTAND om at funnet er forstått, ikke en bryter
# som gjør vakten stille. Samme form som `health.godta_volum()`: en verdi
# skrevet til en fil som committes, med begrunnelse, dato og hvem.
#
# Den kvitterer ut ETT FUNN — (felt, signaturen til verdien) — og aldri
# et SLAG. Kvitteres «personform» som helhet, passerer et femte navn i
# stillhet, og det er nøyaktig den feilen kvitteringen ikke skal kunne
# gjøre.

def _kvittering(tmp_path, monkeypatch, saker, dato="2026-09-19",
                av="Heine Nordboe", grunn="Målt, se notatet.",
                filnavn=None):
    import json

    mappe = tmp_path / "kvitteringer"
    mappe.mkdir(exist_ok=True)
    (mappe / (filnavn or f"{dato}.json")).write_text(json.dumps({
        "dato": dato, "kvittert_av": av, "begrunnelse": grunn,
        "saker": saker}), encoding="utf-8")
    monkeypatch.setattr(vakt, "KVITTERING_DIR", mappe)
    return mappe


def _sak(navn, felt="tildelt_navn", **resten):
    return {"felt": felt, "navn": navn,
            "navn_signatur": vakt._signatur(navn), **resten}


def test_kvittert_funn_staar_i_rapporten_men_feller_ikke(lister, tmp_path,
                                                         monkeypatch):
    """Begge halvdeler i én test, fordi det er de to sammen som er
    forskjellen på en kvittering og en bryter."""
    orgnr, navn = lister
    _kvittering(tmp_path, monkeypatch, [_sak("Hansen og Olsen ANS")])
    side = _side('<td data-felt="tildelt_navn">Hansen og Olsen ANS</td>')

    funn = vakt.gransk_tekst(side, orgnr, navn | {"Hansen og Olsen ANS"},
                             kvittert=vakt.kvitteringer())
    personform = [f for f in funn if f.slag == "personform"]
    assert len(personform) == 1, "funnet skal STÅ"
    assert personform[0].kvittert.startswith("2026-09-19")
    assert vakt.ukvittert(funn) == [], "og det skal ikke felle porten"


def test_en_FEMTE_verdi_i_samme_felt_feller_fortsatt(lister, tmp_path,
                                                     monkeypatch):
    """Hele grunnen til at nøkkelen er verdien og ikke slaget."""
    orgnr, navn = lister
    _kvittering(tmp_path, monkeypatch, [_sak("Hansen og Olsen ANS")])
    side = _side('<td data-felt="tildelt_navn">Hansen og Olsen ANS</td>'
                 '<td data-felt="tildelt_navn">Straumen og Vik ANS</td>')

    funn = vakt.gransk_tekst(side, orgnr,
                             navn | {"Hansen og Olsen ANS",
                                     "Straumen og Vik ANS"},
                             kvittert=vakt.kvitteringer())
    igjen = vakt.ukvittert(funn)
    assert [f.slag for f in igjen] == ["personform"]
    assert "#1" not in igjen[0].utdrag  # signaturen, ikke navnet
    assert igjen[0].kvittert == ""


def test_kvitteringen_gjelder_ETT_felt(lister, tmp_path, monkeypatch):
    """Samme verdi i et annet felt er et annet funn. `tildelt_navn` er en
    historisk tildelingsopplysning; `eier_navn` er dagens eier, og de to
    er ikke samme påstand om verden."""
    orgnr, navn = lister
    _kvittering(tmp_path, monkeypatch, [_sak("Hansen og Olsen ANS")])
    side = _side('<td data-felt="eier_navn">Hansen og Olsen ANS</td>')

    funn = vakt.gransk_tekst(side, orgnr, navn | {"Hansen og Olsen ANS"},
                             kvittert=vakt.kvitteringer())
    assert len(vakt.ukvittert(funn)) == 1


def test_ingen_kvitteringer_er_standarden(lister, tmp_path, monkeypatch):
    """En kaller som ikke har lest kvitteringene får dem ikke gratis."""
    orgnr, navn = lister
    _kvittering(tmp_path, monkeypatch, [_sak("Hansen og Olsen ANS")])
    side = _side('<td data-felt="tildelt_navn">Hansen og Olsen ANS</td>')

    funn = vakt.gransk_tekst(side, orgnr, navn | {"Hansen og Olsen ANS"})
    assert all(not f.kvittert for f in funn)


def test_kvittering_uten_begrunnelse_eller_navn_kaster(tmp_path, monkeypatch):
    """En kvittering uten hvem og hvorfor er et flagg. Da er den ikke en
    påstand noen har gått god for, og den skal ikke kunne leses."""
    for manglende in ("av", "grunn"):
        felter = {"av": "Noen", "grunn": "Fordi."}
        felter[manglende] = ""
        _kvittering(tmp_path, monkeypatch, [_sak("Hansen og Olsen ANS")],
                    **felter)
        with pytest.raises(ValueError, match="flagg, ikke en kvittering"):
            vakt.kvitteringer()


def test_signatur_som_ikke_horer_til_navnet_kaster(tmp_path, monkeypatch):
    """Fila er håndskrevet. En kvittering som oppgir navn A og signaturen
    til navn B ville kvittert ut et funn ingen har lest."""
    sak = _sak("Hansen og Olsen ANS")
    sak["navn_signatur"] = vakt._signatur("Et helt annet navn AS")
    _kvittering(tmp_path, monkeypatch, [sak])

    with pytest.raises(ValueError, match="hører ikke til"):
        vakt.kvitteringer()


def test_kvitteringen_kan_TREKKES_av_en_nyere_fil(tmp_path, monkeypatch):
    """Append-only: veien tilbake er en ny fil, ikke en sletting. En
    trukket kvittering skal kunne leses i ettertid."""
    import json

    mappe = _kvittering(tmp_path, monkeypatch, [_sak("Hansen og Olsen ANS")])
    assert len(vakt.kvitteringer()) == 1

    sak = _sak("Hansen og Olsen ANS")
    sak["status"] = "trukket"
    (mappe / "2026-09-26.json").write_text(json.dumps({
        "dato": "2026-09-26", "kvittert_av": "Heine Nordboe",
        "begrunnelse": "Trukket: Brreg-oppslaget gjorde spørsmålet målbart.",
        "saker": [sak]}), encoding="utf-8")

    assert vakt.kvitteringer() == {}


def test_lopenummer_sorteres_som_snapshotene(tmp_path, monkeypatch):
    """`.10` skal komme etter `.2`, ikke mellom `.1` og `.2`. Samme
    sortering som `snapshot.versjoner()`, og samme grunn: rekkefølgen
    avgjør hvilken kvittering som gjelder."""
    assert vakt._dato_og_nummer("2026-09-19") == ("2026-09-19", 1)
    assert vakt._dato_og_nummer("2026-09-19.2") == ("2026-09-19", 2)
    assert (vakt._dato_og_nummer("2026-09-19.10")
            > vakt._dato_og_nummer("2026-09-19.2"))


def test_personformkoden_attribueres_til_feltmerket_verdi(lister):
    """Attribusjonen er det som gjør et funn kvitterbart i det hele tatt.

    «fila inneholder ordet ANS» kan bare kvitteres som et SLAG. «denne
    verdien i dette feltet» kan kvitteres som ETT funn."""
    orgnr, navn = lister
    side = _side('<td data-felt="tildelt_navn">Hansen og Olsen ANS</td>')
    funn = vakt.gransk_tekst(side, orgnr, navn | {"Hansen og Olsen ANS"})

    personform = [f for f in funn if f.slag == "personform"]
    assert len(personform) == 1
    assert personform[0].utdrag.startswith("tildelt_navn ")
    assert personform[0].noekkel == f"tildelt_navn/{vakt._signatur('Hansen og Olsen ANS')}"
    # Navnet står IKKE i rapporten.
    assert "Hansen" not in str(personform[0])


def test_tvetydig_kode_i_et_NAVNEFELT_felles(lister):
    """`DA` er dekar i en `kapasitet_enhet`-celle, og delt ansvar som
    siste ord i et navnefelt. Merkingen sier hvilket av de to det er, og
    da trengs ikke tekstvinduet."""
    orgnr, navn = lister
    side = _side('<td data-felt="tildelt_navn">Hansen og Olsen DA</td>')
    funn = vakt.gransk_tekst(side, orgnr, navn | {"Hansen og Olsen DA"},
                             tvetydige={"DA"})
    assert [f.slag for f in funn] == ["personform"]

    areal = _side('<td data-felt="kapasitet_enhet">DA</td>')
    assert vakt.gransk_tekst(areal, orgnr, navn, tvetydige={"DA"}) == []


def test_attribuert_treff_telles_ikke_dobbelt(lister):
    """Koden inne i en merket verdi skal meldes ÉN gang, ikke både som
    attribuert funn og som løs kode i teksten."""
    orgnr, navn = lister
    side = _side('<td data-felt="tildelt_navn">Hansen og Olsen ANS</td>')
    funn = vakt.gransk_tekst(side, orgnr, navn | {"Hansen og Olsen ANS"})
    assert len([f for f in funn if f.slag == "personform"]) == 1


# ---- endringssidene: FRA-verdien står i øyeblikksbildet før ------------
#
# MÅLT 05.10.2026 mot havbruk-radar-data: porten stoppet på 4
# `ukjent_navn`, alle tidligere navn på et AS i en navneendring på
# /endringer/2026-40/ og /2026-41/. Hvitelista leste bare nyeste
# enhetsregisteret-snapshot, og der heter selskapet noe annet.

@pytest.fixture
def navnebytte(tmp_path, monkeypatch):
    """Et AS som bytter navn mellom 21.09 (uke 39) og 28.09 (uke 40),
    og et ENK som bare står i den eldste fila."""
    rot = tmp_path / "raw"
    mappe = rot / "enhetsregisteret"
    mappe.mkdir(parents=True)
    monkeypatch.setattr(snapshot, "RAW_DIR", rot)
    monkeypatch.setattr(vakt, "RAW_DIR", rot)

    def obs(e, felt, verdi, dato):
        return Observation(entity_id=e, entity_type="selskap",
                           entity_name="", field=felt, value=verdi,
                           source="enhetsregisteret", observed_at=dato)

    for dato, navn in [("2026-09-14", "TESTVIK GAMMEL AS"),
                       ("2026-09-21", "TESTVIK GAMMEL AS"),
                       ("2026-09-28", "TESTVIK NY AS")]:
        rader = [obs("912345678", "navn", navn, dato),
                 obs("912345678", "organisasjonsform", "AS", dato)]
        if dato == "2026-09-21":
            rader += [obs("998877665", "navn", "Kari Nordmann", dato),
                      obs("998877665", "organisasjonsform", "ENK", dato)]
        pl.DataFrame([o.as_dict() for o in rader]).write_parquet(
            mappe / f"{dato}.parquet")
    return rot


def _endringsside(ut, uke, navn):
    side = ut / "endringer" / uke
    side.mkdir(parents=True)
    (side / "index.html").write_text(
        f'<!doctype html><title>x</title><td data-felt="navn">{navn}</td>',
        encoding="utf-8")


def test_fra_verdien_paa_en_endringsside_er_gjort_rede_for(tmp_path,
                                                          navnebytte):
    """Feiler på koden fra før 05.10.2026: da var navnet `ukjent_navn`."""
    ut = tmp_path / "ut"
    _endringsside(ut, "2026-40", "TESTVIK GAMMEL AS")
    assert [f.slag for f in vakt.gransk(ut)] == []
    assert vakt.endringsuker(ut) == {"2026-40"}


def test_uten_endringsside_leses_bare_nyeste(tmp_path, navnebytte):
    """Utvidelsen gjelder ukene bygget VISER, ikke alt som finnes."""
    _orgnr, navn = vakt.hviteliste(tmp_path / "tom")
    assert "TESTVIK NY AS" in navn
    assert "TESTVIK GAMMEL AS" not in navn


def test_det_eldre_bildet_leses_gjennom_doren(tmp_path, navnebytte):
    """F15-vakten: ENK-et i 21.09-fila kommer IKKE inn med utvidelsen."""
    ut = tmp_path / "ut"
    _endringsside(ut, "2026-40", "Kari Nordmann")
    orgnr, navn = vakt.hviteliste(ut)
    assert "TESTVIK GAMMEL AS" in navn
    assert "Kari Nordmann" not in navn and "998877665" not in orgnr
    assert [f.slag for f in vakt.gransk(ut)] == ["ukjent_navn"]


# ---- hvitelista stiller generatorens regel til organisasjonsnavn -------
#
# MÅLT 05.10.2026: 12 `tildelt_navn` på formen «ETTERNAVN, FORNAVN» sto i
# hvitelista fordi de sto i eierskap-snapshotet. Porten gikk god for dem.

@pytest.fixture
def personnavn_i_registeret(tmp_path, monkeypatch):
    rot = tmp_path / "raw"
    monkeypatch.setattr(snapshot, "RAW_DIR", rot)
    monkeypatch.setattr(vakt, "RAW_DIR", rot)

    def obs(kilde, e, felt, verdi, dato="2026-09-28"):
        return Observation(entity_id=e, entity_type="x", entity_name=e,
                           field=felt, value=verdi, source=kilde,
                           observed_at=dato)

    rader = {
        "eierskap": [
            obs("eierskap", "T-T-0001", "eier_navn", "TESTLAKS AS"),
            obs("eierskap", "T-T-0001", "eier_orgnr", "912345678"),
            obs("eierskap", "T-T-0001", "organisasjonsform", "AS"),
            obs("eierskap", "T-T-0001", "tildelt_navn", "TESTVIK, KARI ANNE"),
            obs("eierskap", "T-T-0002", "eier_navn", "TESTLAKS AS"),
            obs("eierskap", "T-T-0002", "eier_orgnr", "912345678"),
            obs("eierskap", "T-T-0002", "organisasjonsform", "AS"),
            obs("eierskap", "T-T-0002", "tildelt_navn", "AS TESTFISK"),
            obs("eierskap", "T-T-0002", "tildelt_orgnr", "923456789"),
        ],
        "eierskap_historikk": [
            obs("eierskap_historikk", "T-T-0001|1", "mottaker_navn",
                "TESTLAND FYLKESKOMMUNE", "2026-12-31"),
            obs("eierskap_historikk", "T-T-0001|1", "mottaker_orgnr",
                "934567890", "2026-12-31"),
            obs("eierskap_historikk", "T-T-0001|1", "mottaker_type",
                "FYLK", "2026-12-31"),
            obs("eierskap_historikk", "T-T-0001|2", "mottaker_navn",
                "KARI ANNE TESTVIK", "2026-12-31"),
            obs("eierskap_historikk", "T-T-0001|2", "mottaker_orgnr",
                "945678901", "2026-12-31"),
        ],
    }
    for kilde, obsene in rader.items():
        mappe = rot / kilde
        mappe.mkdir(parents=True)
        dato = obsene[0].observed_at
        pl.DataFrame([o.as_dict() for o in obsene]).write_parquet(
            mappe / f"{dato}.parquet")
    return rot


def test_hvitelista_holder_ikke_et_navn_som_ikke_er_organisasjon(
        personnavn_i_registeret):
    orgnr, navn = vakt.hviteliste()
    # Står i registeret, og består ikke regelen.
    assert "TESTVIK, KARI ANNE" not in navn
    assert "KARI ANNE TESTVIK" not in navn and "945678901" not in orgnr
    # Består regelen: kode i navnet, eller en form på orgnummeret.
    assert "AS TESTFISK" in navn and "923456789" in orgnr
    assert "TESTLAND FYLKESKOMMUNE" in navn and "934567890" in orgnr
    assert "TESTLAKS AS" in navn


def test_porten_er_roed_paa_et_personnavn_fra_registeret(
        tmp_path, personnavn_i_registeret):
    ut = tmp_path / "ut"
    ut.mkdir()
    (ut / "index.html").write_text(
        '<!doctype html><title>x</title>'
        '<td data-felt="tildelt_navn">TESTVIK, KARI ANNE</td>',
        encoding="utf-8")
    funn = vakt.gransk(ut)
    assert sorted(f.slag for f in funn) == ["personnavn", "ukjent_navn"]
    assert vakt.ukvittert(funn) == funn
    assert "TESTVIK" not in " ".join(str(f) for f in funn)


def test_personnavnprooven_fyrer_uten_hvitelista(lister):
    """Selv med navnet i hvitelista: formen alene er et funn."""
    orgnr, navn = lister
    side = _side('<td data-felt="mottaker_navn">TESTVIK, KARI ANNE</td>')
    funn = vakt.gransk_tekst(side, orgnr, navn | {"TESTVIK, KARI ANNE"})
    assert [f.slag for f in funn] == ["personnavn"]


def test_personnavnprooven_leser_ikke_kommune_og_fylke(lister):
    orgnr, navn = lister
    side = _side("<p>SENJA, TROMS</p>"
                 '<td data-felt="kommune">SENJA, TROMS</td>')
    assert vakt.gransk_tekst(side, orgnr, navn) == []


def test_skjult_navn_maskeres_og_feller_ikke(lister):
    """Vår tekst inneholder koden. Uten maskeringen ville «ANS» i
    «ANS (navn ikke vist)» vært en umerket personformkode i fila."""
    orgnr, navn = lister
    for kode in sorted(persondata.PERSONFORMER):
        side = _side(f'<td data-felt="{vakt.SKJULT_NAVN_FELT}">'
                     f'{vakt.skjult_navn(kode)}</td>')
        assert vakt.gransk_tekst(side, orgnr, navn) == [], kode


def test_skjult_merking_rundt_noe_annet_er_et_funn(lister):
    """Merkingen sier at verdien er VÅR. Står et navn der, skal porten
    ikke la merkingen gjøre det usynlig."""
    orgnr, navn = lister
    side = _side(f'<td data-felt="{vakt.SKJULT_NAVN_FELT}">'
                 f'Hansen og Olsen ANS</td>')
    slag = sorted(f.slag for f in vakt.gransk_tekst(side, orgnr, navn))
    assert slag == ["personform", "ukjent_navn"]


def test_personform_i_navn_er_regelen_og_ikke_en_liste():
    assert vakt.personform_i_navn("TESTVIK OG STRAUM ANS") == "ANS"
    assert vakt.personform_i_navn("Testvik og Straum da") == "DA"
    assert vakt.personform_i_navn("PARTREDERIET X PRE") == "PRE"
    assert vakt.personform_i_navn("SALMAR NORD AS") == ""
    assert vakt.personform_i_navn("ANSGAR HAVBRUK AS") == ""
    assert vakt.personform_i_navn(None) == ""


def test_umerket_personformkode_meldes_fortsatt_som_slag(lister):
    """Det som ikke kan attribueres, kan ikke kvitteres — og skal
    fortsatt meldes. Ellers ville merkingen blitt en vei til å gjøre et
    funn usynlig."""
    orgnr, navn = lister
    side = _side("<p>Foretaket er et ENK.</p>")
    funn = vakt.gransk_tekst(side, orgnr, navn)
    personform = [f for f in funn if f.slag == "personform"]
    assert personform and personform[0].utdrag == "['ENK']"
    assert personform[0].noekkel == ""


# ---- kassen ------------------------------------------------------------
#
# Fra 22.09.2026 står lokalitetsnavnet i tittelform i H1 mens snapshotet
# har det i versaler. Prøvene under er de to sidene av den endringen: at
# den ene skrivemåten møter den andre, og at det IKKE gjør et ukjent
# navn kjent.

def test_tittelform_i_h1_meldes_ikke_naar_versalen_staar_i_dataene():
    """Uten dette ville hver av de 1 782 lokalitetssidene meldt sitt
    eget navn. En vakt som feiler 1 782 ganger på noe som er gjort rede
    for, blir slått av — samme begrunnelse som `_celleverdi()`."""
    navn_ok = {vakt.navnenoekkel("OTERNESET")}
    html = '<h1>Lokalitet 31397 <span data-navn>Oterneset</span></h1>'
    assert vakt.gransk_tekst(html, set(), navn_ok) == []


def test_kassen_gjor_ikke_et_ukjent_navn_kjent():
    """Hullet dette ikke åpner. `casefold()` kan få to skrivemåter av
    den SAMME strengen til å møtes; det kan ikke føre en ny streng inn i
    hvitelista."""
    navn_ok = {vakt.navnenoekkel("OTERNESET")}
    for skrivemaate in ("Kari Nordmann", "KARI NORDMANN", "kari nordmann"):
        html = f'<td data-felt="eier_navn">{skrivemaate}</td>'
        funn = vakt.gransk_tekst(html, set(), navn_ok)
        assert [f.slag for f in funn] == ["ukjent_navn"], skrivemaate


def test_kassen_gjelder_i_csv_ogsaa():
    """To lesemåter av samme spørsmål som kan svare ulikt, er formen F6
    og F7 hadde. CSV-en bruker kolonneoverskriften som merking, men
    stiller det samme spørsmålet."""
    navn_ok = {vakt.navnenoekkel("OTERNESET")}
    csv_ = "navn,kommune\nOterneset,Gulen\n"
    assert vakt.gransk_csv(csv_, set(), navn_ok) == []
    csv_ukjent = "navn,kommune\nEt Annet Sted,Gulen\n"
    funn = vakt.gransk_csv(csv_ukjent, set(), navn_ok)
    assert [f.slag for f in funn] == ["ukjent_navn"]


# ---- søkeindeksen ------------------------------------------------------
#
# Pagefind legger 2 560 filer i utputtet, og de bærer teksten fra
# sidene. Prøvene under holder de tre avgjørelsene om dem sanne. Hele
# begrunnelsen står i docs/design/PAGEFIND.md.

def test_pakket_sideutdrag_granskes_som_tekst(tmp_path):
    """Et `.pf_fragment` er gzip rundt `pagefind_dcd` + JSON, og det
    bærer sidens tekst. Kan ikke pinnes på sha256 (summen endres hver
    uke), kan ikke stå i TEKSTTYPER (det ER ikke tekst) — så det pakkes
    ut og granskes.

    GRENSA, sagt rett ut: et utdrag er REN TEKST. `data-felt` og
    `class="eier"` er strippet bort, så `ukjent_navn` — som bare ser
    det generatoren MERKER — er blind her. De to andre prøvene er det
    ikke: `ukjent_orgnr` leser rå tekst, og personformprøven leser hele
    ord.

    Det er ikke et hull, men det er en grense: HTML-en er artefaktet
    som granskes med merking, og utdraget er avledet av den. Se
    docs/design/PAGEFIND.md."""
    import gzip

    kropp = (b"pagefind_dcd"
             + '{"url":"/selskap/1/","content":"TESTVIK OG STRAUM ANS 912345678"}'
             .encode("utf-8"))
    fil = tmp_path / "nb_abc.pf_fragment"
    fil.write_bytes(gzip.compress(kropp))

    tekst = vakt._tekst(fil)
    assert tekst is not None, "utdraget skal kunne leses"
    assert "TESTVIK OG STRAUM ANS" in tekst

    funn = vakt.gransk_tekst(tekst, set(), set(), fil="nb_abc.pf_fragment")
    assert sorted(f.slag for f in funn) == ["personform", "ukjent_orgnr"]


def test_en_odelagt_pakke_er_ugransket_og_ikke_trygg(tmp_path):
    """En fil som ikke lar seg pakke ut skal stå som `ugranska`, ikke
    hoppes stille over. Det er hele forskjellen på «vi har lest den» og
    «vi kunne ikke lese den»."""
    fil = tmp_path / "nb_def.pf_fragment"
    fil.write_bytes(b"dette er ikke gzip")
    assert vakt._tekst(fil) is None

    funn = vakt.gransk(tmp_path)
    assert [f.slag for f in funn if f.fil.endswith(".pf_fragment")] \
        == ["ugranska"]


# ---- kart uten attribusjon --------------------------------------------


def test_kart_uten_kartverket_er_et_funn():
    """CC BY 4.0 krever navnet der produktet BRUKES. Et kart uten det
    er et lisensbrudd, ikke en glemt kolofon."""
    med_kart = '<figure><svg data-kart viewBox="0 0 10 10"></svg></figure>'
    [f] = vakt.kart_uten_attribusjon(med_kart, fil="forside.html")
    assert f.slag == "kart_uten_attribusjon"


def test_kart_med_kartverket_er_rent():
    med = ('<figure><svg data-kart viewBox="0 0 10 10"></svg>'
           '<figcaption>Kystlinje: <a href="x">© Kartverket</a></figcaption>'
           '</figure>')
    assert vakt.kart_uten_attribusjon(med) == []


def test_en_side_uten_kart_krever_ingen_attribusjon():
    """Lisensen gjelder der produktet brukes. En side uten kart bruker
    det ikke, og skal ikke bære et navn den ikke skylder."""
    assert vakt.kart_uten_attribusjon("<p>ingen kart her</p>") == []


def test_merket_er_attributtet_og_ikke_klassen():
    """En prøve på `class="kystkart"` måtte kjent hver klasse hvert
    kart har, og et nytt kart med en ny klasse ville sluppet gjennom
    stille. `data-kart` settes av malen og er det ene merket."""
    nytt_kart = '<svg class="et-helt-nytt-kart" data-kart></svg>'
    assert vakt.kart_uten_attribusjon(nytt_kart)
    uten_merke = '<svg class="kystkart"></svg>'
    assert vakt.kart_uten_attribusjon(uten_merke) == []


def test_ordtabellene_er_avledet_og_ikke_ugransket(tmp_path):
    """`.pf_index` og `.pf_meta` er CBOR, ikke tekst. Gransket som tekst
    ga de 2 418 FALSKE funn 22.09.2026: rammen limer sammen nabotokener,
    og «20260126» + en lengdebyte blir ni siffer på rad.

    De står som AVLEDET av tekstutdragene, som er gransket. Prøven
    under holder at de ikke meldes som `ugranska` — og
    `test_hvert_indeksert_sideutdrag_granskes` holder at derivasjonen
    er sann.

    `.pf_filter` kom 25.09.2026 med sidetypefilteret og er den samme
    konstruksjonen: en CBOR-tabell over hvilke sider som har hvilken
    filterverdi, bygget av den samme utlesningen."""
    (tmp_path / "nb_1.pf_index").write_bytes(b"\x1f\x8b vilkarlig cbor")
    (tmp_path / "nb_2.pf_meta").write_bytes(b"\x1f\x8b vilkarlig cbor")
    (tmp_path / "nb_3.pf_filter").write_bytes(b"\x1f\x8b vilkarlig cbor")
    assert vakt.gransk(tmp_path) == []
    assert vakt.AVLEDEDE_TYPER == {".pf_index", ".pf_meta", ".pf_filter"}


def test_hvert_indeksert_sideutdrag_granskes(tmp_path):
    """DERIVASJONEN, håndhevet.

    Ordtabellene står som gjort rede for fordi de er bygget av den
    SAMME teksten som utdragene, og utdragene granskes. Argumentet
    hviler på at det finnes ett utdrag per indeksert side. Holder ikke
    det, er tabellen bygget av noe vakten ikke har sett — og da er
    unntaket i `AVLEDEDE_TYPER` en blindsone og ikke en avledning.

    Prøven leser `pagefind-entry.json`, som Pagefind skriver, og
    sammenligner mot filene på disk."""
    import gzip
    import json

    pf = tmp_path / "pagefind"
    (pf / "fragment").mkdir(parents=True)
    (pf / "index").mkdir()
    for navn in ("nb_a", "nb_b"):
        (pf / "fragment" / f"{navn}.pf_fragment").write_bytes(
            gzip.compress(b'pagefind_dcd{"url":"/x/","content":"ord"}'))
    (pf / "index" / "nb_i.pf_index").write_bytes(b"cbor")
    (pf / "pagefind-entry.json").write_text(
        json.dumps({"languages": {"nb": {"page_count": 2}}}), encoding="utf-8")

    assert vakt.utdrag_dekker_indeksen(pf) == (2, 2)

    # Og motsatt: en side uten utdrag skal SES.
    (pf / "pagefind-entry.json").write_text(
        json.dumps({"languages": {"nb": {"page_count": 3}}}), encoding="utf-8")
    assert vakt.utdrag_dekker_indeksen(pf) == (3, 2)


# =============================================== porten og kodeproveniensen

def _kodefil(rot, kilde, navn, **kolonner):
    mappe = rot / kilde
    mappe.mkdir(parents=True, exist_ok=True)
    data = {"entity_id": ["1"], "entity_type": ["selskap"],
            "entity_name": ["A"], "field": ["navn"], "value": ["A"],
            "source": [kilde], "observed_at": ["2026-09-22"]}
    data.update({k: [v] for k, v in kolonner.items()})
    pl.DataFrame(data).write_parquet(mappe / navn)


def test_snapshot_uten_kodeproveniens_feller_ikke_porten(tmp_path, monkeypatch):
    """1 833 filer er skrevet før regelen fantes. En port som falt på
    dem ville falt for alltid, og en port som alltid faller blir slått
    av. De telles i stedet, hver kjøring."""
    monkeypatch.setattr(vakt, "RAW_DIR", tmp_path)
    monkeypatch.setattr(vakt.snapshot, "RAW_DIR", tmp_path)
    _kodefil(tmp_path, "falsk", "2026-09-22.parquet")

    assert vakt.kodeproveniensfunn() == []
    [tall] = vakt.kodeproveniens_ukjente()
    assert tall.slag == "kodeproveniens_ukjent"
    assert "1 filer" in tall.utdrag


def test_snapshot_med_tomt_felt_er_et_funn(tmp_path, monkeypatch):
    """Feltet finnes, altså har den stemplende koden kjørt — og visste
    likevel ikke. Det er noe annet enn en fil fra før regelen."""
    monkeypatch.setattr(vakt, "RAW_DIR", tmp_path)
    monkeypatch.setattr(vakt.snapshot, "RAW_DIR", tmp_path)
    _kodefil(tmp_path, "falsk", "2026-09-22.parquet",
             kode_commit="", kode_rent="")

    [funn] = vakt.kodeproveniensfunn()
    assert funn.slag == "kodeproveniens" and "tomt" in funn.utdrag
    assert vakt.kodeproveniens_ukjente() == []


def test_urent_arbeidstre_er_et_funn(tmp_path, monkeypatch):
    monkeypatch.setattr(vakt, "RAW_DIR", tmp_path)
    monkeypatch.setattr(vakt.snapshot, "RAW_DIR", tmp_path)
    monkeypatch.setattr(vakt.kodeproveniens, "paa_origin_main", lambda s: (True, "test"))
    _kodefil(tmp_path, "falsk", "2026-09-22.parquet",
             kode_commit="e" * 40, kode_rent="nei")

    [funn] = vakt.kodeproveniensfunn()
    assert funn.slag == "kodeproveniens" and "ikke rent" in funn.utdrag


def test_commit_utenfor_origin_main_er_et_funn(tmp_path, monkeypatch):
    """F15 i sin rene form: koden fantes, men bare hos én maskin."""
    monkeypatch.setattr(vakt, "RAW_DIR", tmp_path)
    monkeypatch.setattr(vakt.snapshot, "RAW_DIR", tmp_path)
    monkeypatch.setattr(vakt.kodeproveniens, "paa_origin_main", lambda s: (False, "test"))
    _kodefil(tmp_path, "falsk", "2026-09-22.parquet",
             kode_commit="f" * 40, kode_rent="ja")

    [funn] = vakt.kodeproveniensfunn()
    assert "origin/main" in funn.utdrag


def test_pushet_og_rent_gir_ingen_funn(tmp_path, monkeypatch):
    monkeypatch.setattr(vakt, "RAW_DIR", tmp_path)
    monkeypatch.setattr(vakt.snapshot, "RAW_DIR", tmp_path)
    monkeypatch.setattr(vakt.kodeproveniens, "paa_origin_main", lambda s: (True, "test"))
    _kodefil(tmp_path, "falsk", "2026-09-22.parquet",
             kode_commit="a" * 40, kode_rent="ja")

    assert vakt.kodeproveniensfunn() == []
    assert vakt.kodeproveniens_ukjente() == []


# ---- Pagefinds wasm: en regel, ikke en sum ----------------------------

def _wasm_gz(navn: str,
             wasm: bytes = b"pagefind_dcd\0asm\x01\0\0\0modul") -> bytes:
    """gzip med FNAME i hodet rundt `pagefind_dcd` + wasm, slik Pagefind
    pakker sine (MÅLT på den ekte fila 07.10.2026)."""
    import gzip
    import io
    buf = io.BytesIO()
    with gzip.GzipFile(filename=navn, mode="wb", fileobj=buf, mtime=0) as g:
        g.write(wasm)
    return buf.getvalue()


def _binaer(tmp_path, versjon: str, innebakt: bytes) -> str:
    """En «pagefind» som svarer på --version og bærer bytene etter seg —
    der det ekte programmet bærer dem innebakt."""
    sti = tmp_path / "pagefind"
    sti.write_bytes(f'#!/bin/sh\necho "{versjon}"\nexit 0\n'.encode()
                    + innebakt)
    sti.chmod(0o755)
    vakt._BINAERER.pop(str(sti), None)
    return str(sti)


NB = f"pagefind_web_bg.nb.{vakt.PAGEFIND_VERSJON}.wasm"


def test_pagefinds_egen_wasm_godtas(tmp_path):
    fil = _wasm_gz(NB)
    b = _binaer(tmp_path, f"pagefind {vakt.PAGEFIND_VERSJON}", b"xx" + fil)
    assert vakt.pagefind_wasm("pagefind/wasm.nb.pagefind", fil, b) == ""


@pytest.mark.parametrize("hva,rel,fil,versjon,innebakt,ventet", [
    ("ikke i binæren", "pagefind/wasm.nb.pagefind", _wasm_gz(NB),
     None, b"annet", "står ikke i"),
    ("annen versjon", "pagefind/wasm.nb.pagefind", _wasm_gz(NB),
     "pagefind 1.5.0", "SAMME", "svarer «pagefind 1.5.0»"),
    ("annet språk i hodet", "pagefind/wasm.nb.pagefind",
     _wasm_gz(NB.replace(".nb.", ".sv.")), None, "SAMME", "gzip-hodet"),
    ("ikke wasm", "pagefind/wasm.nb.pagefind",
     _wasm_gz(NB, b"<html>hei</html>"), None, "SAMME", "ikke pagefind_dcd"),
    ("wasm uten halen", "pagefind/wasm.nb.pagefind",
     _wasm_gz(NB, b"\0asm\x01\0\0\0"), None, "SAMME", "ikke pagefind_dcd"),
    ("ikke gzip", "pagefind/wasm.nb.pagefind", b"\0asm\x01\0\0\0",
     None, "SAMME", "gzip-hodet"),
])
def test_wasm_som_ikke_er_pagefinds_egen_avvises(tmp_path, hva, rel, fil,
                                                   versjon, innebakt, ventet):
    b = _binaer(tmp_path, versjon or f"pagefind {vakt.PAGEFIND_VERSJON}",
                fil if innebakt == "SAMME" else innebakt)
    assert ventet in vakt.pagefind_wasm(rel, fil, b)


def test_uten_binaer_lukker_regelen_seg():
    assert "ingen pagefind-binær" in vakt.pagefind_wasm(
        "pagefind/wasm.nb.pagefind", _wasm_gz(NB), "")


def test_porten_bruker_regelen_paa_wasm_og_ikke_ellers(tmp_path, monkeypatch,
                                                       snapshotmappe):
    """Godkjent wasm er ingen funn. En wasm som feiler regelen er
    `ugranska` MED grunnen. En annen binærfil berøres ikke av regelen."""
    ut = tmp_path / "ut"
    (ut / "pagefind").mkdir(parents=True)
    god = _wasm_gz(NB)
    (ut / "pagefind" / "wasm.nb.pagefind").write_bytes(god)
    (ut / "pagefind" / "wasm.unknown.pagefind").write_bytes(
        _wasm_gz(f"pagefind_web_bg.unknown.{vakt.PAGEFIND_VERSJON}.wasm",
                 b"pagefind_dcd\0asm\x01\0\0\0annen"))
    (ut / "data.parquet").write_bytes(b"PAR1binaertsoppel")
    b = _binaer(tmp_path, f"pagefind {vakt.PAGEFIND_VERSJON}", god)
    monkeypatch.setenv("HAVBRUK_PAGEFIND", b)
    funn = {f.fil: f for f in vakt.gransk(ut)}
    assert "pagefind/wasm.nb.pagefind" not in funn
    assert funn["pagefind/wasm.unknown.pagefind"].slag == "ugranska"
    assert "står ikke i" in funn["pagefind/wasm.unknown.pagefind"].utdrag
    assert funn["data.parquet"].slag == "ugranska"


def test_wasm_pinnes_ikke_lenger_paa_sum():
    """Mac-summene sto i BINAERFILER_VERKTOY fram til 07.10.2026. En sum
    kan bare stemme for én plattform; regelen dekker begge."""
    assert not hasattr(vakt, "BINAERFILER_VERKTOY")
    assert "2feab03d140476c959ca2b69830b84c8292403085d8280a381b140632e8a7274" \
        not in vakt.BINAERFILER_ALLE


# ---- pakkede nedlastinger: .xlsx og .zip -------------------------------
#
# Fra 07.10.2026 går lusetall og ukesfiler ut som regneark og ZIP. Begge
# er arkiver, og vakten pakker dem ut og stiller de samme prøvene på
# innholdet som på HTML og CSV. Regnearkene her bygges for hånd med
# `zipfile`: prøven skal lese det som står i fila, og en fikstur skrevet
# av det samme biblioteket som skriver nettstedets filer ville prøvd
# biblioteket mot seg selv.

_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def _xlsx(ark: dict[str, list[list]], ekstra: dict[str, bytes] | None = None,
          kjerne: str = "") -> bytes:
    """En minimal, gyldig `.xlsx`. Strenger går til sharedStrings, tall
    står som tall — samme form som et regnearkprogram skriver."""
    import io
    import zipfile
    from xml.sax.saxutils import escape

    delte: list[str] = []

    def celle(ref: str, v) -> str:
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return f'<c r="{ref}"><v>{v}</v></c>'
        delte.append(str(v))
        return f'<c r="{ref}" t="s"><v>{len(delte) - 1}</v></c>'

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        arkliste, rels = [], []
        for i, (navn, rader) in enumerate(ark.items(), 1):
            xml_rader = "".join(
                f'<row r="{r}">' + "".join(
                    celle(f"{chr(65 + k)}{r}", v)
                    for k, v in enumerate(rad) if v != "") + "</row>"
                for r, rad in enumerate(rader, 1))
            z.writestr(f"xl/worksheets/sheet{i}.xml",
                       f'<worksheet xmlns="{_NS}"><sheetData>{xml_rader}'
                       f"</sheetData></worksheet>")
            arkliste.append(f'<sheet name="{escape(navn)}" sheetId="{i}" '
                            f'r:id="rId{i}"/>')
            rels.append(f'<Relationship Id="rId{i}" Type="ws" '
                        f'Target="worksheets/sheet{i}.xml"/>')
        z.writestr("xl/workbook.xml",
                   f'<workbook xmlns="{_NS}" xmlns:r="{_R}"><sheets>'
                   + "".join(arkliste) + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<Relationships xmlns="http://schemas.openxmlformats.org/'
                   'package/2006/relationships">' + "".join(rels)
                   + "</Relationships>")
        z.writestr("xl/sharedStrings.xml",
                   f'<sst xmlns="{_NS}">' + "".join(
                       f"<si><t>{escape(s)}</t></si>" for s in delte)
                   + "</sst>")
        # PAKKENS EGEN RELASJONSFIL, som hvert ekte regneark har. Den
        # manglet i første utgave av denne fiksturen, og derfor så ingen
        # test at `Path(".rels").suffix` er tom — se `_endelse()`.
        z.writestr("_rels/.rels",
                   '<Relationships xmlns="http://schemas.openxmlformats.org/'
                   'package/2006/relationships"/>')
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("docProps/core.xml",
                   "<coreProperties><created>2026-10-07T00:00:00Z</created>"
                   f"<creator>Kystloggen</creator>{kjerne}</coreProperties>")
        for navn, innhold in (ekstra or {}).items():
            z.writestr(navn, innhold)
    return buf.getvalue()


def _zip(medlemmer: dict[str, bytes | str]) -> bytes:
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for navn, innhold in medlemmer.items():
            z.writestr(navn, innhold)
    return buf.getvalue()


_REN_DATA = [["entity_id", "entity_name", "kommune"],
             ["912345678", "Nordlaks Oppdrett", "BODØ"]]
_REN_OM = [["Felt", "Verdi"], ["Kilde", "Data levert av BarentsWatch"]]


def test_et_rent_regneark_og_en_ren_zip_gir_ingen_funn(tmp_path,
                                                      snapshotmappe):
    """Den ufarlige siden: uten den er resten av prøvene verdiløse, for
    en vakt som feller alt som er pakket blir slått av."""
    ut = tmp_path / "ut"
    ut.mkdir()
    (ut / "a.xlsx").write_bytes(_xlsx({"Data": _REN_DATA,
                                       "Om dataene": _REN_OM}))
    (ut / "a.zip").write_bytes(_zip({
        "a.csv": "entity_id,entity_name\n912345678,Nordlaks Oppdrett\n",
        "metadata.json": '{"dc:title": "ren"}',
        "README.txt": "Data levert av BarentsWatch\n"}))
    assert vakt.gransk(ut) == []


def test_regnearket_var_ugransket_for_07_10(tmp_path, snapshotmappe):
    """Ankeret for hva som endret seg: fram til 07.10.2026 var en
    `.xlsx` `ugranska`. Nå leses den — og et ark med et ukjent navn i
    en navnekolonne felles, med arket i stien."""
    ut = tmp_path / "ut"
    ut.mkdir()
    (ut / "a.xlsx").write_bytes(_xlsx({"Data": [
        ["entity_id", "entity_name"], ["", "Kari Nordmann"]]}))
    funn = vakt.gransk(ut)
    assert [(f.fil, f.slag) for f in funn] == [("a.xlsx!/Data", "ukjent_navn")]
    assert "Kari" not in str(funn[0])


def test_personform_i_fritekst_paa_om_arket_felles(lister):
    """«Om dataene» er fritekst i CELLER, ikke kommentarlinjer. En
    CSV-prøve alene ville bare sett kolonnene, og en entydig personform-
    kode midt i en forklaring ville gått ut."""
    orgnr, navn = lister
    funn = vakt.gransk_xlsx(_xlsx({"Om dataene": [
        ["Felt", "Verdi"], ["Merknad", "Eieren er et ENK"]]}),
        "a.xlsx", orgnr, navn)
    assert [(f.fil, f.slag) for f in funn] == [
        ("a.xlsx!/Om dataene", "personform")]


def test_tvetydig_kode_i_regneark_leses_av_kolonnen(lister, monkeypatch):
    """`DA` er dekar i `kapasitet_enhet` og delt ansvar i
    `organisasjonsform`. I et ark er det kolonnen som avgjør, som i CSV."""
    orgnr, navn = lister
    monkeypatch.setattr(persondata, "PERSONFORMER",
                        frozenset(persondata.PERSONFORMER | {"DA"}))
    ark = _xlsx({"Data": [["kapasitet_enhet", "organisasjonsform"],
                          ["DA", ""]]})
    assert vakt.gransk_xlsx(ark, "a.xlsx", orgnr, navn,
                            tvetydige={"DA"}) == []
    ark = _xlsx({"Data": [["kapasitet_enhet", "organisasjonsform"],
                          ["", "DA"]]})
    assert [f.slag for f in vakt.gransk_xlsx(
        ark, "a.xlsx", orgnr, navn, tvetydige={"DA"})] == ["personform"]


def test_orgnummer_som_tallcelle_felles(lister):
    """Et regneark lagrer tall som tall. Et orgnummer skrevet som tall
    står i `<v>`, ikke i sharedStrings — og skal ses der også."""
    orgnr, navn = lister
    funn = vakt.gransk_xlsx(_xlsx({"Data": [["entity_id"], [998877665]]}),
                            "a.xlsx", orgnr, navn)
    assert [f.slag for f in funn] == ["ukjent_orgnr"]


def test_raatt_tidsstempel_i_celle_felles_men_ikke_i_dokumentegenskapene(
        lister):
    """`docProps/core.xml` SKAL ha `dcterms:created` med klokkeslett —
    det er formatet, som `<updated>` i en feed. En celle er det leseren
    ser."""
    orgnr, navn = lister
    ren = _xlsx({"Data": _REN_DATA})
    assert vakt.gransk_xlsx(ren, "a.xlsx", orgnr, navn) == []
    skitten = _xlsx({"Data": [["hentet"], ["2026-10-05T04:12:00+00:00"]]})
    assert [f.slag for f in vakt.gransk_xlsx(
        skitten, "a.xlsx", orgnr, navn)] == ["raatt_tidsstempel"]


def test_persondata_i_dokumentegenskapene_felles(lister):
    """Dokumentegenskapene er ikke synlige i arket, men de følger med
    fila. Persondataprøvene gjelder dem."""
    orgnr, navn = lister
    funn = vakt.gransk_xlsx(
        _xlsx({"Data": _REN_DATA}, kjerne="<subject>998877665</subject>"),
        "a.xlsx", orgnr, navn)
    assert [(f.fil, f.slag) for f in funn] == [
        ("a.xlsx!/docProps/core.xml", "ukjent_orgnr")]


def test_uferdig_tekst_og_reposti_i_regneark_felles(lister):
    orgnr, navn = lister
    funn = vakt.gransk_xlsx(_xlsx({"Om dataene": [
        ["Felt", "Verdi"], ["Lisens", "TODO"],
        ["Se", "docs/RUNBOOK.md"]]}), "a.xlsx", orgnr, navn)
    assert sorted(f.slag for f in funn) == ["reposti", "uferdig"]


def test_ukjent_del_i_regnearket_er_ugransket(lister):
    """Et innebygd bilde eller et makroprosjekt er ikke XML. Vi skriver
    ingen, og en som dukker opp skal vakten si at den ikke har lest."""
    orgnr, navn = lister
    funn = vakt.gransk_xlsx(
        _xlsx({"Data": _REN_DATA}, ekstra={"xl/vbaProject.bin": b"\x00\x01"}),
        "a.xlsx", orgnr, navn)
    assert [(f.fil, f.slag) for f in funn] == [
        ("a.xlsx!/xl/vbaProject.bin", "ugranska")]


def test_et_ulesbart_regneark_er_ugransket(tmp_path, snapshotmappe):
    ut = tmp_path / "ut"
    ut.mkdir()
    (ut / "a.xlsx").write_bytes(b"PK\x03\x04 ikke et regneark")
    assert [f.slag for f in vakt.gransk(ut)] == ["ugranska"]


def test_zip_medlemmer_granskes_som_om_de_laa_utpakket(tmp_path,
                                                      snapshotmappe):
    """Hvert medlem får prøvene for SIN type: CSV-en per kolonne,
    JSON og tekst som tekst — og en ukjent type er ugranska, inni et
    arkiv som utenfor."""
    ut = tmp_path / "ut"
    ut.mkdir()
    (ut / "a.zip").write_bytes(_zip({
        "data.csv": "entity_id,entity_name\n,Kari Nordmann\n",
        "metadata.json": '{"merknad": "TODO"}',
        "README.txt": "Hentet 2026-10-05T04:12:00+00:00\n",
        "rader.parquet": b"PAR1",
        "inni.xlsx": _xlsx({"Om dataene": [["Felt"], ["et ENK"]]}),
    }))
    assert sorted((f.fil, f.slag) for f in vakt.gransk(ut)) == [
        ("a.zip!/README.txt", "raatt_tidsstempel"),
        ("a.zip!/data.csv", "ukjent_navn"),
        ("a.zip!/inni.xlsx!/Om dataene", "personform"),
        ("a.zip!/metadata.json", "uferdig"),
        ("a.zip!/rader.parquet", "ugranska"),
    ]


def test_mappa_og_arkivet_faar_de_samme_proevene(tmp_path, snapshotmappe):
    """Én funksjon for tekstprøvene, `tekstfunn()`. En CSV som feller
    porten utpakket, skal felle den med de samme funnene inni en ZIP."""
    tekst = "entity_id,entity_name\n998877665,Kari Nordmann\n# TODO\n"
    los, pakket = tmp_path / "los", tmp_path / "pakket"
    los.mkdir()
    pakket.mkdir()
    (los / "d.csv").write_text(tekst, encoding="utf-8")
    (pakket / "d.zip").write_bytes(_zip({"d.csv": tekst}))
    a = [(f.slag, f.utdrag, f.antall) for f in vakt.gransk(los)]
    b = [(f.slag, f.utdrag, f.antall) for f in vakt.gransk(pakket)]
    assert a and a == b


def test_endelsen_paa_et_punktfilnavn():
    """`_rels/.rels` har endelsen `.rels`, ikke ingen."""
    assert vakt._endelse("_rels/.rels") == ".rels"
    assert vakt._endelse("xl/_rels/workbook.xml.rels") == ".rels"
    assert vakt._endelse("[Content_Types].xml") == ".xml"
    assert vakt._endelse("README") == ""
    assert vakt._endelse("mappe.v2/README") == ""


# ---- kildene en side viser har sin attribusjon (rødt lag F11, F14) -------

_VILKAAR = {
    "lusetall": ("Data levert av BarentsWatch",
                 "Opplysninger om lakselus, rensefisk og medikamentbruk er "
                 "hentet fra Mattilsynet."),
    "sjotemperatur": ("Data levert av BarentsWatch",),
    "akvakultur": ("Kilde: Fiskeridirektoratet",),
    "ekspertgruppen": None,
}


def _side_med(kropp: str, bunn: str = "", jsonld: dict | None = None) -> str:
    import json as _json
    hode = ("" if jsonld is None else
            f'<script type="application/ld+json">{_json.dumps(jsonld)}</script>')
    return (f"<html><head>{hode}</head><body>{kropp}"
            f"<footer>{bunn}</footer></body></html>")


def test_omraadesiden_med_lusetall_uten_barentswatch_er_et_funn():
    """F11, feilen laget med vilje: «Uker over lusegrensa» merket som
    lusetall, og bunnteksten har bare Fiskeridirektoratet."""
    import publiseringsvakt as vakt
    side = _side_med('<div data-kilde="lusetall">65 av 3 793 uker</div>',
                     "Kilde: Fiskeridirektoratet")
    funn = vakt.kilder_uten_attribusjon(side, "produksjonsomrade/4/index.html",
                                        vilkaar=_VILKAAR)
    assert {f.slag for f in funn} == {"kilde_uten_attribusjon"}
    tekst = " ".join(f.utdrag for f in funn)
    assert "Data levert av BarentsWatch" in tekst and "Mattilsynet" in tekst


def test_begge_setningene_paa_siden_er_rent():
    import publiseringsvakt as vakt
    side = _side_med('<div data-kilde="lusetall">65</div>',
                     "Data levert av BarentsWatch Opplysninger om lakselus, "
                     "rensefisk og medikamentbruk er hentet fra Mattilsynet.")
    assert vakt.kilder_uten_attribusjon(side, vilkaar=_VILKAAR) == []


def test_herkomstlinja_alene_krever_utgiverens_felles_setning():
    """«BarentsWatch · uke 33» sier ikke om det er lusetall eller
    sjøtemperatur: da kreves det begge krever, og ikke mer."""
    import publiseringsvakt as vakt
    side = _side_med('<span class="herkomst">BarentsWatch · uke 33</span>')
    funn = vakt.kilder_uten_attribusjon(side, vilkaar=_VILKAAR)
    assert len(funn) == 1 and "Data levert av BarentsWatch" in funn[0].utdrag
    ok = _side_med('<span class="herkomst">BarentsWatch · uke 33</span>',
                   "Data levert av BarentsWatch")
    assert vakt.kilder_uten_attribusjon(ok, vilkaar=_VILKAAR) == []


def test_creditText_med_bare_foerste_setning_er_et_funn():
    """F14: tvillingen hadde «Data levert av BarentsWatch» og ikke
    dataeierlinja."""
    import publiseringsvakt as vakt
    bunn = ("Data levert av BarentsWatch Opplysninger om lakselus, rensefisk "
            "og medikamentbruk er hentet fra Mattilsynet.")
    jsonld = {"@type": "Dataset", "isBasedOn": [
        {"@type": "Dataset", "name": "lusetall",
         "creditText": "Data levert av BarentsWatch"}]}
    side = _side_med('<div data-kilde="lusetall">1</div>', bunn, jsonld)
    funn = vakt.kilder_uten_attribusjon(side, vilkaar=_VILKAAR)
    assert [f.utdrag for f in funn] == [
        "JSON-LD lusetall: creditText mangler «Opplysninger om lakselus, "
        "rensefisk og medikamentbruk er hentet fra Mattilsynet.»"]


def test_vist_kilde_som_mangler_i_isBasedOn_er_et_funn():
    import publiseringsvakt as vakt
    jsonld = {"@type": "Dataset", "isBasedOn": [
        {"@type": "Dataset", "name": "akvakultur",
         "creditText": "Kilde: Fiskeridirektoratet"}]}
    side = _side_med('<td data-kilde="sjotemperatur">0,5</td>',
                     "Kilde: Fiskeridirektoratet Data levert av BarentsWatch",
                     jsonld)
    funn = vakt.kilder_uten_attribusjon(side, vilkaar=_VILKAAR)
    assert [f.utdrag for f in funn] == [
        "data-kilde=sjotemperatur vises, men står ikke i JSON-LD isBasedOn"]


def test_ubelagt_kilde_paa_en_side_er_et_funn():
    import publiseringsvakt as vakt
    side = _side_med('<p data-kilde="ekspertgruppen">moderat</p>')
    funn = vakt.kilder_uten_attribusjon(side, vilkaar=_VILKAAR)
    assert len(funn) == 1 and "ekspertgruppen" in funn[0].utdrag


def test_kildeprøven_kjoerer_for_hver_html_side():
    import publiseringsvakt as vakt
    side = _side_med('<div data-kilde="lusetall">65</div>')
    funn = vakt.tekstfunn("produksjonsomrade/4/index.html", ".html", side,
                          set(), set())
    assert any(f.slag == "kilde_uten_attribusjon" for f in funn)
