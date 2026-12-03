"""Tallene øverst på forsiden og ukessidene sier hva de teller.

Til 23.11.2026 sto «Fisk til stede 77» i typestolpene like ved setningen
«Fisk til stede: 36 lokaliteter gikk fra nei til ja, 39 fra ja til nei»
(75). 77 er endringer, 75 er lokaliteter, og typen «Fisk til stede» er
hele biomasselaget: også artene.

MÅLT 23.11.2026 over de 13 ukene med endringer: i 4 av dem (uke 40, 41,
43 og 47) er typebrikken større enn de to tallene i setningen, og resten
er hver gang `arter_tilstede` og `antall_arter` på lokaliteter der fisken
sto hele tida. Setningen gjør nå rede for resten, så de tre tallene
summerer til brikka, og stolpene heter «Endringer etter type».

R1c punkt 6 (03.12.2026): et eierskifte er én rad per tillatelse, og
tallene på ukesiden teller radene som står der. MÅLT på HEAD før: uke 49
sa «47 endringer» og «Eierskap 42» over 42 rader om 11 tillatelser, og sju
brikker viste 0. Prøvene nederst holder hver ukeside og typeside i bygget
mot sine egne tabeller, og tabellen mot ukefila.

De siste prøvene trenger et bygget nettsted (`HAVBRUK_NETTSTED`) og
hoppes over uten.
"""
import html
import json
import os
import re
from pathlib import Path

import pytest

import nettsted

ALLE = frozenset({"eierskap", "biomasselag", "akvakultur"})


def _h(felt, eid, til=""):
    return {"type": "biomasse", "kildefelt": felt, "entity_id": eid, "til": til}


def _fisk(ledet) -> str:
    return next(s for s in nettsted._ukefakta(ledet, ALLE) if "isk til stede" in s)


# --------------------------------------------------------------- setningen

def test_setningen_gjoer_rede_for_resten_av_typen():
    """Én lokalitet fikk en art til uten at fisken kom eller gikk: to
    rader i samme type. 1 + 2 + 2 er de fem endringene brikka teller."""
    ledet = [_h("har_fisk", "1", "Ja"), _h("har_fisk", "2", "Nei"),
             _h("har_fisk", "3", "Nei"),
             _h("arter_tilstede", "4", "Laks;Regnbueørret"),
             _h("antall_arter", "4", "2")]
    assert _fisk(ledet) == ("Fisk til stede: 1 lokalitet gikk fra nei til ja, "
                            "2 fra ja til nei. 2 endringer til gjaldt arter.")


def test_uten_rest_er_setningen_som_foer():
    ledet = [_h("har_fisk", "1", "Ja"), _h("har_fisk", "2", "Nei")]
    assert _fisk(ledet) == ("Fisk til stede: 1 lokalitet gikk fra nei til ja, "
                            "1 fra ja til nei.")


def test_bare_artsendringer_staar_uten_til():
    ledet = [_h("arter_tilstede", "4", "Laks")]
    assert _fisk(ledet) == ("Ingen lokaliteter endret status for fisk til stede. "
                            "1 endring gjaldt arter.")


def test_et_annet_felt_i_typen_kalles_ikke_arter():
    ledet = [_h("har_fisk", "1", "Ja"), _h("lokalitet_status", "5", "AKTIV")]
    assert _fisk(ledet).endswith("1 endring til gjaldt annet.")


@pytest.mark.parametrize("ledet", [
    [_h("har_fisk", str(i), "Ja") for i in range(36)]
    + [_h("har_fisk", str(100 + i), "Nei") for i in range(39)]
    + [_h("arter_tilstede", "999", "Laks"), _h("antall_arter", "999", "2")],
    [_h("har_fisk", "1", "Ja"), _h("har_fisk", "1", "Nei"), _h("har_fisk", "1", "Ja")],
    [_h("arter_tilstede", "4", "Laks")],
    [],
])
def test_tallene_i_setningen_summerer_til_typens_rader(ledet):
    """Også når samme lokalitet gikk samme vei to ganger i uka: den telles
    én gang som lokalitet, og den andre raden står i resten."""
    assert sum(_tall_i_setningen(_fisk(ledet))) == len(ledet)


def test_setningen_er_under_avsnittsgrensa_med_store_tall():
    ledet = ([_h("har_fisk", str(i), "Ja") for i in range(1234)]
             + [_h("har_fisk", str(5000 + i), "Nei") for i in range(1234)]
             + [_h("lokalitet_status", str(9000 + i), "X") for i in range(123)])
    import publiseringsvakt
    assert len(_fisk(ledet)) <= publiseringsvakt.AVSNITTSGRENSE, _fisk(ledet)


def test_typen_sier_at_den_ogsaa_teller_artene():
    hva = {k["id"]: k["hva"] for k in nettsted.ENDRINGSTYPER}["biomasse"]
    assert hva == "om det står fisk på lokaliteten, og hvilke arter"


def test_forsidens_stolper_heter_endringer_etter_type():
    mal = (Path(nettsted.__file__).parent / "maler" / "forside.html.j2").read_text(
        encoding="utf-8")
    assert '<figcaption class="etikett">Endringer etter type</figcaption>' in mal
    assert ">Etter type<" not in mal


# --------------------------------------------------- mot portens bygg

NETTSTED = Path(os.environ.get("HAVBRUK_NETTSTED", "") or "/finnes-ikke")
trenger_bygg = pytest.mark.skipif(
    not (NETTSTED / "endringer").is_dir() or not (NETTSTED / "index.html").is_file(),
    reason="HAVBRUK_NETTSTED peker ikke på et bygget nettsted med forside og /endringer/")

SETNING = re.compile(
    r"^(?:Fisk til stede: (\d[\d\s]*) lokalitet(?:er)? gikk fra nei til ja, "
    r"(\d[\d\s]*) fra ja til nei\.|Ingen lokaliteter endret status for fisk til stede\.)"
    r"(?: (\d[\d\s]*) endring(?:er)?(?: til)? gjaldt (?:arter|annet)\.)?$")


def _tall_i_setningen(setning: str) -> list[int]:
    m = SETNING.match(" ".join(html.unescape(setning).split()))
    assert m, setning
    return [int("".join(x.split())) for x in m.groups() if x]


def _avsnitt(markup: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", markup)).split())


def _fakta(side: str) -> list[str]:
    liste = re.search(r'<ul class="uke-fakta">(.*?)</ul>', side, re.S)
    return [_avsnitt(x) for x in re.findall(r"<li>(.*?)</li>", liste.group(1), re.S)] \
        if liste else []


def _ukesider() -> list[Path]:
    return sorted(p for p in (NETTSTED / "endringer").glob("*/index.html")
                  if re.fullmatch(r"\d{4}-\d{2}", p.parent.name))


@trenger_bygg
def test_brikka_og_setningen_summerer_paa_hver_ukeside():
    """«Fisk til stede N» på brikka er N endringer, og tallene i
    faktasetningen under summerer til N. Uker uten setning (kilden ble
    ikke sammenlignet) har ingen brikke: en type med null står ikke
    (R1c, 03.12.2026)."""
    sider = _ukesider()
    assert len(sider) >= 10, "fant ikke ukesidene"
    feil, med_rest, med_brikke = [], 0, 0
    for fil in sider:
        side = fil.read_text(encoding="utf-8")
        n = _brikker(side).get("Fisk til stede", 0)
        med_brikke += bool(n)
        setning = [s for s in _fakta(side) if "isk til stede" in s]
        if not setning:
            if n:
                feil.append((fil.parent.name, n, "ingen setning"))
            continue
        tall = _tall_i_setningen(setning[0])
        if sum(tall) != n:
            feil.append((fil.parent.name, n, setning[0]))
        med_rest += len(tall) == 3
        if "Alle <span" not in side or "endringer" not in _avsnitt(
                re.search(r'<ul class="typemerker".*?</li>', side, re.S).group(0)):
            feil.append((fil.parent.name, "den første brikka sier ikke «endringer»"))
    assert not feil, feil[:5]
    assert med_brikke >= 5, "fant ikke brikka «Fisk til stede» på ukesidene"
    assert med_rest >= 1, "ingen uke i bygget har en rest; prøven har ikke sett tilfellet"


@trenger_bygg
def test_forsiden_merker_stolpene_som_endringer_og_summerer_likt():
    side = (NETTSTED / "index.html").read_text(encoding="utf-8")
    stolper = re.search(r'<figure class="typestolper">(.*?)</figure>', side, re.S)
    assert stolper, "forsiden har ingen typestolper"
    assert "Endringer etter type" in _avsnitt(stolper.group(1))
    par = dict(re.findall(
        r'<span class="typestolpe-type">([^<]*)</span>\s*'
        r'<span class="typestolpe-tall">([^<]*)</span>', stolper.group(1)))
    setning = [s for s in _fakta(side) if "isk til stede" in s]
    if "Fisk til stede" in par and setning:
        n = int("".join(html.unescape(par["Fisk til stede"]).split()))
        assert sum(_tall_i_setningen(setning[0])) == n, (n, setning[0])
    # Samme setninger som øverst på den nyeste ukessiden, uten «Ingen …»
    # (16b): en slik linje står aldri først og vises bare på ukessiden.
    uka = _fakta(_ukesider()[-1].read_text(encoding="utf-8"))
    forside = _fakta(side)
    assert not [s for s in forside if s.startswith("Ingen")]
    assert [s for s in forside if _tillatelser_i(s) is None] == [
        s for s in uka if _tillatelser_i(s) is None and not s.startswith("Ingen")]
    # EIERSKIFTENE står ved navn på ukesiden og som ETT antall på forsiden
    # (R1c punkt 6): flata «Denne uka i registrene» ved siden av nevner
    # allerede det største ved navn. Antallet er summen av ukesidens.
    eier = [s for s in forside if _tillatelser_i(s) is not None]
    paa_uka = sum(_tillatelser_i(s) or 0 for s in uka)
    assert len(eier) == (1 if paa_uka else 0), eier
    for s in eier:
        assert re.fullmatch(r"\d[\d\s]* tillatelser? fikk ny eier\.", s), s
        assert _tillatelser_i(s) == paa_uka, (s, uka)


# ------------------------------------- et eierskifte er én rad (R1c, 6)

EIERSETNING = re.compile(
    r"^(?:(\d[\d\s]*) tillatelser?|(Tillatelse) \S+|(Ingen) tillatelser)"
    r"(?: i [^.:]*?)?(?: til)? (?:gikk fra .+ til .+|fikk ny eier(?:: .+)?)\.$")
ORGNR = "Eiers organisasjonsnummer"


def _heltall(tekst: str) -> int:
    return int("".join(html.unescape(tekst).split()))


def _tillatelser_i(setning: str) -> int | None:
    """Hvor mange tillatelser en setning om eierskifter gjelder. None når
    setningen handler om noe annet."""
    m = EIERSETNING.match(setning)
    if not m:
        return None
    return _heltall(m.group(1)) if m.group(1) else (1 if m.group(2) else 0)


def _brikker(side: str) -> dict[str, int]:
    """{navn: tall} for brikkene på en ukeside eller typeside, «Alle»
    medregnet. Bare lenkene: en brikke som ikke fører noe sted, er ikke
    en brikke."""
    liste = re.search(r'<ul class="typemerker".*?</ul>', side, re.S)
    assert liste, "fant ikke brikkene"
    return {_avsnitt(navn): _heltall(tall) for navn, tall in re.findall(
        r'<a class="typemerke[^"]*"[^>]*>(.*?)<span class="typemerke-tall">([^<]*)</span>',
        liste.group(0), re.S)}


def _rader(side: str, tabell: str) -> list[str]:
    """Radene i en av sidens tabeller, som markup."""
    m = re.search(rf'<table id="{tabell}".*?</table>', side, re.S)
    return re.findall(r'<tr data-type="[^"]*".*?</tr>', m.group(0), re.S) if m else []


def _radtype(rad: str) -> str:
    return re.match(r'<tr data-type="([^"]*)"', rad).group(1)


def _celle(rad: str, felt: str) -> str:
    return re.search(rf'<td[^>]*data-felt="{felt}"[^>]*>(.*?)</td>', rad, re.S).group(1)


def _eierrad(rad: str) -> dict:
    """En rad av typen eierskap: dagen, tillatelsen, feltet som leder
    raden, og feltene bak den."""
    endring = _celle(rad, "endringstekst")
    foran, _, bak = endring.partition('<details class="radfelt">')
    return {"dato": re.search(r'<time datetime="([^"]+)"', rad).group(1),
            "gjelder": _avsnitt(re.search(r'<td class="gjelder"[^>]*>(.*?)</td>',
                                          rad, re.S).group(1)),
            "leder": _avsnitt(foran),
            "tittel": _avsnitt((re.search(r"<summary>(.*?)</summary>", bak, re.S)
                                or [None, ""])[1]),
            "bak": [_avsnitt(x) for x in re.findall(r"<li>(.*?)</li>", bak, re.S)]}


def _sammendrag(side: str) -> list[str]:
    blokk = re.search(r'<div class="uke-sammendrag">(.*?)</div>', side, re.S).group(1)
    return [_avsnitt(x) for x in re.findall(r"<p[^>]*>(.*?)</p>", blokk, re.S)]


def _typesider() -> list[Path]:
    return sorted(p for p in (NETTSTED / "endringer").glob("*/*/index.html")
                  if re.fullmatch(r"\d{4}-\d{2}", p.parent.parent.name))


@trenger_bygg
def test_ingen_brikke_viser_null():
    """Filterbrikker med 0 vises ikke (R1c punkt 6): hver brikke som står
    der, er en lenke til en side med rader. MÅLT 03.12.2026 på HEAD før:
    fem til ni brikker med 0 per ukeside."""
    sider = _ukesider() + _typesider()
    assert len(sider) >= 100, "fant ikke ukesidene og typesidene"
    feil = []
    for fil in sider:
        side = fil.read_text(encoding="utf-8")
        liste = re.search(r'<ul class="typemerker".*?</ul>', side, re.S).group(0)
        brikker = _brikker(side)
        nuller = [navn for navn, n in brikker.items() if not n and navn != "Alle"]
        # HVERT LISTEPUNKT ER EN LENKE MED ET TALL: ingen dempet brikke.
        if (nuller or "typemerke--tom" in side or "aria-disabled" in liste
                or liste.count("<li>") != len(brikker)):
            feil.append((str(fil.relative_to(NETTSTED)), nuller))
    assert not feil, feil[:5]


@trenger_bygg
def test_tallene_paa_hver_ukeside_teller_radene_som_staar_der():
    """Tellinger på siden teller det leseren ser (R1c punkt 6).

      «N endringer i uke …»   radene i hovedtabellen, uten de M som
                              «telles ikke» (felt som kom eller gikk)
      «Alle N»                det samme N
      hver typebrikke         radene av den typen i hovedtabellen og i
                              selskapsdelen, og ingen brikke uten rader
      tabelltittelen          radene i hovedtabellen
    """
    navn = {k["navn"]: k["id"] for k in nettsted.ENDRINGSTYPER}
    sider = _ukesider()
    assert len(sider) >= 10, "fant ikke ukesidene"
    feil = []
    for fil in sider:
        side, uke = fil.read_text(encoding="utf-8"), fil.parent.name
        hoved, egen = _rader(side, "endringer-uke"), _rader(side, "endringer-selskapsdata")
        avsnitt = _sammendrag(side)
        n = _heltall(re.match(r"(\d[\d\s]*) endring(?:er)? i uke ", avsnitt[0]).group(1))
        utenfor = [re.match(r"(\d[\d\s]*) rad(?:er)? telles ikke", a) for a in avsnitt]
        m = sum(_heltall(x.group(1)) for x in utenfor if x)
        brikker = _brikker(side)
        if n + m != len(hoved):
            feil.append((uke, "overskriften", n, m, len(hoved)))
        if brikker.pop("Alle") != n:
            feil.append((uke, "«Alle»", n))
        per_type: dict[str, int] = {}
        for rad in hoved + egen:
            per_type[_radtype(rad)] = per_type.get(_radtype(rad), 0) + 1
        if {navn[b]: antall for b, antall in brikker.items()} != per_type:
            feil.append((uke, "brikkene", brikker, per_type))
        tittel = _avsnitt(re.search(
            r'<p class="tabelltittel" id="endringer-uke-tittel">(.*?)</p>', side, re.S).group(1))
        if _heltall(re.match(r"(\d[\d\s]*) vesentlige? rad", tittel).group(1)) != len(hoved):
            feil.append((uke, "tabelltittelen", tittel, len(hoved)))
    assert not feil, feil[:5]


@trenger_bygg
def test_tallene_paa_hver_typeside_teller_radene_som_staar_der():
    """«N av M rader i uke … er eierskap.» N er radene i tabellen på
    typesiden og tallet på typens brikke, og M er summen av brikkene."""
    navn = {k["navn"]: k["id"] for k in nettsted.ENDRINGSTYPER}
    sider = _typesider()
    assert len(sider) >= 100, "fant ikke typesidene"
    feil = []
    for fil in sider:
        side, typen = fil.read_text(encoding="utf-8"), fil.parent.name
        hvor = f"{fil.parent.parent.name}/{typen}"
        n, m = (_heltall(x) for x in re.match(
            r"(\d[\d\s]*) av (\d[\d\s]*) rad(?:er)? i uke ", _sammendrag(side)[0]).groups())
        brikker = {navn[b]: antall for b, antall in _brikker(side).items() if b != "Alle"}
        rader = _rader(side, "endringer-uke")
        if not (n == len(rader) == brikker.get(typen, 0)) or m != sum(brikker.values()):
            feil.append((hvor, n, m, len(rader), brikker))
        if {_radtype(r) for r in rader} - {typen}:
            feil.append((hvor, "en annen type i tabellen"))
    assert not feil, feil[:5]


@trenger_bygg
def test_et_eierskifte_er_en_rad_per_tillatelse_og_ukefila_har_hver_rad():
    """«Eier: Nova Sea AS → Mowi ASA», ikke fire rader. De andre feltene
    for samme tillatelse samme dag står bak <details> i raden, og i
    filene som før: ukefilas eierskapsrader er radene på siden og feltene
    bak dem, verken flere eller færre."""
    sider = _ukesider()
    feil, samlet, bak = [], 0, 0
    for fil in sider:
        side, uke = fil.read_text(encoding="utf-8"), fil.parent.name
        rader = [_eierrad(r) for tabell in ("endringer-uke", "endringer-uke-tekniske")
                 for r in _rader(side, tabell) if _radtype(r) == "eierskap"]
        # ÉN RAD per tillatelse og dag.
        sett = [(r["gjelder"], r["dato"]) for r in rader]
        if len(sett) != len(set(sett)):
            feil.append((uke, "to rader om samme tillatelse samme dag",
                         sorted(x for x in set(sett) if sett.count(x) > 1)[:3]))
        for r in rader:
            # NAVNET LEDER når uka har en rad om det, og tittelen på
            # <summary> nevner feltene som står bak.
            felt = [x.split(":")[0] for x in [r["leder"]] + r["bak"]]
            if "Eier" in felt and felt[0] != "Eier":
                feil.append((uke, r["gjelder"], "navnet leder ikke", felt))
            if len(set(felt)) != len(felt) or bool(r["bak"]) != bool(r["tittel"]):
                feil.append((uke, r["gjelder"], "feltene bak raden", felt, r["tittel"]))
            # «Eiers» står ikke i tittelen: raden sier at det gjelder eieren.
            if r["bak"] and [f.lower().removeprefix("eiers ") for f in felt[1:]] != [
                    x.lower() for x in re.split(r", | og ", r["tittel"])]:
                feil.append((uke, r["gjelder"], "tittelen", r["tittel"], felt[1:]))
        fila = json.loads((fil.parent / "endringer.json").read_text(encoding="utf-8"))
        i_fila = sum(h["type"] == "eierskap" for h in fila["hendelser"])
        paa_siden = sum(1 + len(r["bak"]) for r in rader)
        if i_fila != paa_siden:
            feil.append((uke, "fila og siden", i_fila, paa_siden))
        samlet += sum(bool(r["bak"]) for r in rader)
        bak += sum(len(r["bak"]) for r in rader)
    assert not feil, feil[:5]
    assert samlet >= 20 and bak >= 40, (
        f"{samlet} samlede rader med {bak} felt bak: prøven har ikke sett tilfellet")


@trenger_bygg
def test_sammendraget_nevner_tillatelsene_som_fikk_ny_eier():
    """Sammendraget øverst samler eierskifter med samme fra og til i én
    setning med kommunene. Setningene summerer til tillatelsene med en rad
    om eierens organisasjonsnummer i tabellen under: et selskap som bare
    skiftet navn, er ikke et eierskifte."""
    feil, med_navn = [], 0
    for fil in _ukesider():
        side, uke = fil.read_text(encoding="utf-8"), fil.parent.name
        rader = [_eierrad(r) for r in _rader(side, "endringer-uke")
                 if _radtype(r) == "eierskap"]
        skiftet = {r["gjelder"] for r in rader
                   if any(x.startswith(ORGNR + ":") for x in [r["leder"]] + r["bak"])}
        setninger = [s for s in _fakta(side) if _tillatelser_i(s) is not None]
        if sum(_tillatelser_i(s) for s in setninger) != len(skiftet):
            feil.append((uke, len(skiftet), setninger))
        if len(setninger) > nettsted.EIERSETNINGER + 1:
            feil.append((uke, "for mange setninger", setninger))
        med_navn += sum(" gikk fra " in s for s in setninger)
        # NAVNENE ER FELTMERKET, så porten holder dem mot registrene.
        liste = re.search(r'<ul class="uke-fakta">(.*?)</ul>', side, re.S)
        for punkt in re.findall(r"<li>(.*?)</li>", liste.group(1), re.S) if liste else []:
            if (_tillatelser_i(_avsnitt(punkt)) is not None and " gikk fra " in punkt
                    and punkt.count('data-felt="eier_navn"') != 2):
                feil.append((uke, "navn uten feltmerke", punkt))
    assert not feil, feil[:5]
    assert med_navn >= 4, f"{med_navn} setninger med navn: prøven har ikke sett tilfellet"


@trenger_bygg
def test_uke_49_har_eierskiftet_som_elleve_rader_og_to_setninger():
    """Heines eksempel (R1c punkt 6), frosset på radene observert
    30.11.2026: ti tillatelser fra Nova Sea AS til Mowi ASA og én fra
    Vesterålen Havbruk AS til Kime Akva AS. 42 rader i ukefila, 11 på
    siden."""
    side = (NETTSTED / "endringer" / "2026-49" / "index.html").read_text(encoding="utf-8")
    fakta = _fakta(side)
    assert "10 tillatelser i Lurøy og Meløy gikk fra Nova Sea AS til Mowi ASA." in fakta
    assert ("Tillatelse TF-I-0004 i Ibestad gikk fra Vesterålen Havbruk AS til "
            "Kime Akva AS.") in fakta
    rader = [x for x in (_eierrad(r) for r in _rader(side, "endringer-uke")
                         if _radtype(r) == "eierskap") if x["dato"] == "2026-11-30"]
    assert len(rader) == 11
    assert sum(1 + len(r["bak"]) for r in rader) == 42
    [nova] = [r for r in rader if r["gjelder"] == "Tillatelse N-L-0031"]
    assert nova["leder"] == "Eier: Nova Sea AS → Mowi ASA"
    assert nova["tittel"] == "Organisasjonsnummer, eiertype og organisasjonsform"
    assert nova["bak"] == ["Eiers organisasjonsnummer: 961056268 → 964118191",
                           "Eiertype: aksjeselskap → allmennaksjeselskap",
                           "Organisasjonsform: AS → ASA"]
    # TYPEN OG FORMEN var de samme før og etter: to felt, ett bak raden.
    [kime] = [r for r in rader if r["gjelder"] == "Tillatelse TF-I-0004"]
    assert kime["leder"] == "Eier: Vesterålen Havbruk AS → Kime Akva AS"
    assert kime["bak"] == ["Eiers organisasjonsnummer: 998030919 → 925155748"]
    fila = json.loads((NETTSTED / "endringer" / "2026-49" / "endringer.json").read_text(
        encoding="utf-8"))
    assert sum(h["type"] == "eierskap" and h["observert"] == "2026-11-30"
               for h in fila["hendelser"]) == 42
