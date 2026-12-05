"""Råkoder (R1c, 03.12.2026): registerets koder står ikke i synlig tekst.

MÅLT 03.12.2026 i bygget av f0b91ea, i synlig tekst utenfor <details>:

  KOMM-MATF og 18 andre etiketter   10 201 treff, i kolonnen «Formål» på
                                    lokalitets- og selskapssidene
  AKTIV                              2 872 treff, biomasselagets status
  LimitedLiabilityCompany og
  PublicLimitedCompany               31 treff hver, i endringsradene

Leseren er fra næringa og kan ikke registerkodene (BRIEF.md: «Ingen
interne ord i synlig tekst»). Siden viser ordet, lest av kildens egen
kodeliste eller dokumentasjon (`visningsord.TILLATELSESTYPE`, `EIERTYPE`,
`LOKALITETSSTATUS`, `FORMAAL`), og koden står ett klikk unna og i
ukefilene.

De siste prøvene trenger et bygget nettsted (`HAVBRUK_NETTSTED`) og
kjøres i porten. Prøven mot arkivet trenger datarepoet ved siden av
kodrepoet og hoppes over uten.
"""
import csv
import functools
import gzip
import io
import json
import os
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

import nettsted
import visningsord
from sources.eierskap import er_person
from tests.test_nettsted import _felles_stubb

NETTSTED = Path(os.environ.get("HAVBRUK_NETTSTED", "") or "/finnes-ikke")
trenger_bygg = pytest.mark.skipif(
    not (NETTSTED / "index.html").is_file(),
    reason="HAVBRUK_NETTSTED peker ikke på et bygget nettsted")

ARKIV = (Path(__file__).resolve().parents[2] / "havbruk-radar-data" / "data"
         / "arkiv" / "eierskap")

# Tabellene som kom i R1c, etter feltet de gjelder.
TABELLER = {
    "tillatelse_type": visningsord.TILLATELSESTYPE,
    "tillatelse_formal": visningsord.FORMAAL,
    "eier_type": visningsord.EIERTYPE,
    "lokalitet_status": visningsord.LOKALITETSSTATUS,
}


# ------------------------------------------------------------ tabellene


@pytest.fixture(autouse=True)
def _tom_teller():
    """`UKJENTE` er bokføring på modulnivå, og andre prøver fyller den."""
    visningsord.UKJENTE.clear()
    yield
    visningsord.UKJENTE.clear()


def test_kodene_har_ord():
    v = visningsord.verdi
    assert v("tillatelse_type", "KOMM-MATF") == "kommersiell, matfisk"
    assert v("tillatelse_type", "SLAK-MATF") == "slaktemerd, matfisk"
    assert v("tillatelse_formal", "FORSKNING") == "forskning"
    assert v("eier_type", "LimitedLiabilityCompany") == "aksjeselskap"
    assert v("eier_type", "PublicLimitedCompany") == "allmennaksjeselskap"
    assert v("mottaker_type", "Municipality") == "kommune"
    assert v("lokalitet_status", "AKTIV") == "aktiv"
    assert not visningsord.UKJENTE


def test_ordene_er_smaa_bokstaver_og_ingen_er_koden_selv():
    for felt, tabell in TABELLER.items():
        for kode, ord_ in tabell.items():
            assert ord_ == ord_.lower(), (felt, kode)
            assert ord_ != kode, (felt, kode)


def test_etiketten_er_formaal_og_produksjonsstadium():
    """Første ledd i ordet er formålet, slik `tillatelse_formal` vises."""
    formaal = set(visningsord.FORMAAL.values())
    for kode, ord_ in visningsord.TILLATELSESTYPE.items():
        foran, komma, bak = ord_.partition(", ")
        assert komma and bak, kode
        assert foran in formaal, (kode, foran)


def test_en_persontype_har_ikke_noe_ord():
    """Regel 3: en eier som er en person, vises ikke. Tabellen skal ikke
    ha et ord som får en slik rad til å se ut som et selskap."""
    for kode in visningsord.EIERTYPE:
        assert not er_person(kode), kode
    for kode in ("Person", "SoleProprietorship", "JointLiabilityCompany",
                 "UnlimitedLiabilityCompany", "JointlyOwnedShippingCompany"):
        assert kode not in visningsord.EIERTYPE, kode


def test_en_kode_uten_ord_vises_ordrett_og_telles():
    assert visningsord.verdi("tillatelse_type", "NY-TYPE") == "NY-TYPE"
    assert visningsord.verdi("lokalitet_status", "NEDLAGT") == "NEDLAGT"
    assert visningsord.UKJENTE[("tillatelse_type", "NY-TYPE")] == 1
    assert visningsord.UKJENTE[("lokalitet_status", "NEDLAGT")] == 1


def _nyeste_arkiv() -> Path | None:
    """Nyeste UKENTLIGE arkiv av eierskap. De daglige har «.daglig.» i navnet."""
    filer = sorted(p for p in ARKIV.glob("*.json.gz") if ".daglig." not in p.name)
    return filer[-1] if filer else None


@pytest.mark.skipif(_nyeste_arkiv() is None,
                    reason="datarepoet står ikke ved siden av kodrepoet")
def test_hver_etikett_i_nyeste_arkiv_har_registerets_ord():
    """Ordet er registerets eget: formålet og produksjonsstadiet på samme
    tillatelse, med små bokstaver. Prøven leser nyeste arkiv, så en etikett
    registeret tar i bruk, eller en som skifter betydning, feller den."""
    with gzip.open(_nyeste_arkiv(), "rt", encoding="utf-8") as f:
        tillatelser = json.load(f)["tillatelser"]
    assert len(tillatelser) > 2000
    par: dict[str, set] = {}
    for t in tillatelser:
        type_ = t.get("type") or {}
        par.setdefault(type_.get("tag"), set()).add(
            (type_.get("intentionValue"), type_.get("productionStageValue")))
    assert len(par) >= 15
    for etikett, verdier in sorted(par.items()):
        assert len(verdier) == 1, (etikett, verdier)
        formaal, stadium = next(iter(verdier))
        assert visningsord.FORMAAL.get(formaal) == formaal.lower(), formaal
        assert visningsord.TILLATELSESTYPE.get(etikett) == \
            f"{formaal.lower()}, {stadium.lower()}", etikett


# ----------------------------------------------- siden viser ordet


def _rad(felt, gammel, ny, endring="endret", kilde="eierskap", eid="N-L-0031"):
    return {"entity_id": eid, "entity_type": "tillatelse", "entity_name": eid,
            "field": felt, "old_value": gammel, "new_value": ny,
            "change_type": endring, "source": kilde,
            "observed_at": "2026-11-30", "forrige_observed_at": "2026-11-23",
            "forrige_fetched_at": "", "published_at": "",
            "forrige_published_at": ""}


def test_endringsraden_viser_ordet_og_fila_beholder_koden():
    h = nettsted._hendelse(
        _rad("eier_type", "LimitedLiabilityCompany", "PublicLimitedCompany"),
        _felles_stubb())
    assert (h["fra"], h["til"]) == ("aksjeselskap", "allmennaksjeselskap")
    assert (h["fra_fil"], h["til_fil"]) == ("LimitedLiabilityCompany",
                                            "PublicLimitedCompany")
    uke = {"slug": "2026-49", "hendelser": [h]}
    (rad,) = nettsted._ukens_rader(uke)
    assert (rad["fra"], rad["til"]) == ("LimitedLiabilityCompany",
                                        "PublicLimitedCompany")


def test_fila_er_uendret_for_feltene_som_hadde_ord_fra_for():
    """Ukefilene har hatt «tonn» siden 16.09.2026, og beholder det. Bare
    feltene i `KODE_I_FILER` bærer kildens kode i fila."""
    h = nettsted._hendelse(_rad("kapasitet_enhet", "TN", "STK"), _felles_stubb())
    assert (h["fra"], h["til"]) == ("tonn", "stykk")
    assert (h["fra_fil"], h["til_fil"]) == ("tonn", "stykk")
    for felt in visningsord.KODE_I_FILER:
        assert felt in visningsord.KODET, felt
        assert visningsord.filverdi(felt, " X ") == "X"
    assert visningsord.filverdi("kapasitet_enhet", "TN") == "tonn"


def test_en_ny_og_en_borte_rad_har_samme_tekst_i_fila():
    """`ny` og `borte` er slått sammen per oppføring og bærer vår egen
    tekst, ikke en kode."""
    for endring in ("ny", "borte"):
        h = nettsted._hendelse(_rad("eier_type", None, "LimitedLiabilityCompany",
                                    endring=endring), _felles_stubb())
        assert (h["fra_fil"], h["til_fil"]) == (h["fra"], h["til"]), endring


def test_tillatelsesraden_har_ordet_og_koden():
    rad = nettsted._eierrad("T-D-0009", {
        "eier_navn": "SALMAR OPPDRETT AS", "eier_orgnr": "928957489",
        "eier_type": "LimitedLiabilityCompany", "tillatelse_type": "KOMM-MATF",
        "kapasitet": "1022.0", "kapasitet_enhet": "TN",
        "tildelt_tid": "2004-09-29T00:00:00Z", "tildelt_navn": "SALMAR NORD AS"})
    assert rad["type"] == "kommersiell, matfisk"
    assert rad["type_kode"] == "KOMM-MATF"


def test_kodelista_har_en_linje_per_etikett_med_ord():
    rader = [{"type_kode": "KOMM-MATF"}, {"type_kode": "FORS-MATF"},
             {"type_kode": "KOMM-MATF"}, {"type_kode": ""},
             # Uten ord står koden alt i tabellen, og lista har ingenting å si.
             {"type_kode": "NY-TYPE"}]
    assert nettsted.tillatelseskoder(rader) == [
        {"kode": "KOMM-MATF", "ord": "kommersiell, matfisk"},
        {"kode": "FORS-MATF", "ord": "forskning, matfisk"}]
    assert not visningsord.UKJENTE, "lista skal ikke telle en kode som ukjent"
    assert nettsted.tillatelseskoder([]) == []


def test_maanedsraden_viser_ordet_og_hentingene_kildens_verdi():
    b = nettsted._biolagstripe(
        [{"dato": "2026-09-15", "har_fisk": "Ja", "arter_tilstede": "Laks",
          "antall_arter": "1", "siste_rapport": "2026-08-31",
          "lokalitet_status": "AKTIV"}], ["2026-09-15"])
    assert b["maaneder"][0]["status_vist"] == "aktiv"
    assert b["maaneder"][0]["status"] == "AKTIV"
    assert b["ruter"][0]["status"] == "AKTIV"


# --------------------------------------------- synlig tekst i et bygg
#
# TEKSTEN EN LESER MØTER UTEN Å ÅPNE NOE. Det som står bak en <details>,
# er med bare der det står i dens egen <summary>; `open` teller ikke, for
# en åpen <details> lukkes av skriptet (`data-lukk-ved-js`). Attributtene
# en leser eller en skjermleser møter, er med: aria-label, title, alt og
# placeholder. Utenfor står skript, stil og maler, «Siter»-boksene,
# nedlastingslenkene, og blokka med søkeord som verken synes eller leses
# opp (`.visuelt-skjult` med `aria-hidden`, se base.html.j2).

_TOMME = frozenset({"area", "base", "br", "col", "embed", "hr", "img",
                    "input", "link", "meta", "param", "source", "track", "wbr"})
_HOPP = frozenset({"script", "style", "template"})
_ATTRIBUTTER = ("aria-label", "title", "alt", "placeholder")
# Filnavn og adresser er ikke tekst: «2026-48.yml.komplett.ots», «/om/#siter».
_FIL = re.compile(r"\S*\.(?:md|yml|ots|csv|json|xlsx|zip|xml|txt|no)\b\S*"
                  r"|(?<!\w)/[\w/.<>#-]+", re.I)


class _Synlig(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stabel: list[tuple[str, frozenset]] = []
        self.biter: list[str] = []
        self._i_tittel = False

    def _har(self, flagg: str) -> bool:
        return any(flagg in f for _, f in self.stabel)

    def _synlig(self) -> bool:
        if any(self._har(x) for x in ("hopp", "skjult", "siter", "last")):
            return False
        details = [i for i, (t, _) in enumerate(self.stabel) if t == "details"]
        if not details:
            return True
        # Bak ÉN <details>, og da i dens egen <summary>.
        return len(details) == 1 and any(
            t == "summary" for t, _ in self.stabel[details[0] + 1:])

    def handle_starttag(self, tagg, attrs):
        a = dict(attrs)
        if tagg == "title" and not self._har("body"):
            self._i_tittel = True
        if tagg == "meta" and a.get("name") == "description":
            self.biter.append(a.get("content") or "")
        klasser = (a.get("class") or "").split()
        flagg = set()
        if tagg in _HOPP:
            flagg.add("hopp")
        if tagg == "body":
            flagg.add("body")
        if "visuelt-skjult" in klasser and a.get("aria-hidden") == "true":
            flagg.add("skjult")
        if "siterboks" in klasser or "siterbar" in klasser:
            flagg.add("siter")
        if tagg == "a" and "download" in a:
            flagg.add("last")
        if tagg not in _TOMME:
            self.stabel.append((tagg, frozenset(flagg)))
        # Attributtene på <details> og <summary> selv møter leseren utenfor.
        if (self._synlig() or tagg in ("details", "summary")) \
                and not (flagg & {"hopp", "skjult", "siter", "last"}):
            self.biter.extend(a[n] for n in _ATTRIBUTTER if a.get(n))

    def handle_endtag(self, tagg):
        if tagg == "title":
            self._i_tittel = False
        for i in range(len(self.stabel) - 1, -1, -1):
            if self.stabel[i][0] == tagg:
                del self.stabel[i:]
                break

    def handle_data(self, data):
        if self._i_tittel or (self._har("body") and self._synlig()):
            self.biter.append(data)


def synlig_utenfor_details(side: str) -> str:
    """Synlig tekst utenfor <details>, med mellomrommene slått sammen."""
    p = _Synlig()
    p.feed(side)
    return " ".join(_FIL.sub(" ", " ".join(p.biter)).split())


@functools.lru_cache(maxsize=None)
def synlig_i_bygget(rel: str) -> str:
    """Det samme for én side i portens bygg. Huskes, så prøvene som leser
    alle sidene (denne og `test_leserord`), leser hver side én gang."""
    return synlig_utenfor_details((NETTSTED / rel).read_text(encoding="utf-8"))


def sider_i_bygget() -> list[str]:
    return sorted(p.relative_to(NETTSTED).as_posix()
                  for p in NETTSTED.rglob("*.html") if "pagefind" not in p.parts)


def test_leseren_tar_ikke_med_det_som_staar_bak_et_klikk():
    side = """<html><head><title>Tittel</title>
      <meta name="description" content="Beskrivelsen"></head><body>
      <div class="visuelt-skjult" aria-hidden="true"><span>SKJULT-ORD</span></div>
      <p title="hjelpetekst">Synlig <a href="x.md" download>Nedlasting</a></p>
      <p class="visuelt-skjult">For skjermleseren</p>
      <script>var KODE_I_SKRIPT = 1;</script>
      <details open><summary>Sammendraget</summary><p>BAK-KLIKK</p>
        <details><summary>Indre</summary><p>Innerst</p></details></details>
      <p class="siterbar">Sitatet</p>
      <p>Les fila.yml og /om/#siter her</p></body></html>"""
    assert synlig_utenfor_details(side) == (
        "Tittel Beskrivelsen hjelpetekst Synlig For skjermleseren "
        "Sammendraget Les og her")


# ------------------------------------------------- mot portens bygg

# Et tillatelsesnummer (N-ME-0901, T-D-0009) er ikke en kode.
TILLATELSE = re.compile(r"\b[A-ZÆØÅ]{1,3}(?:-[A-ZÆØÅ]{1,3})?-\d{3,4}\b")
# Formene en råkode har: sammenskrevne engelske ord (LimitedLiabilityCompany),
# versaler med bindestrek eller understrek (KOMM-MATF, OTHER_FISH), og et
# helt ord i versaler på fire tegn eller mer (AKTIV).
FORMER = {
    "sammenskrevet": re.compile(r"\b[A-Z][a-z]+(?:[A-Z][a-z]+)+\b"),
    "med bindestrek": re.compile(r"\b[A-ZÆØÅ]{2,}(?:[-_][A-ZÆØÅ0-9]{2,})+\b"),
    "versaler": re.compile(r"(?<![-\w])[A-ZÆØÅ]{4,}(?![-\w])"),
}

# UNNTAK, med grunn: ord som har formen, men ikke er en kode fra et
# register. Et unntak som ikke lenger står på noen side, feller prøven:
# da skal det ut.
UNNTAK = {
    "BarentsWatch": "navnet på kilden, slik den skriver det selv",
    "BarentsWatchs": "samme navn i genitiv: «BarentsWatchs vurdering» ved "
                     "brakklagt på lokalitetssidene (R1c punkt 8)",
    "NLOD": "Norsk lisens for offentlige data, lisensens eget kortnavn",
    "JSON": "filformatet, i nedlastingsknappene på ukesidene",
    "JavaScript": "teknikken søket trenger, i linja på /sok/ som sier hva "
                  "som står der uten den",
    "NCMM": "del av et lokalitetsnavn; `visningsord.INITIALORD` holder "
            "forkortelsen i versaler",
    "HØGÅS": "lokalitetsnavn i en påstand på /fasiten/havbruksfondet-2026/, "
             "gjengitt ordrett fra den låste fila",
    "NMDC-1923112433": "datasettets egen identifikator hos Norwegian Marine "
                       "Data Centre, i tabellen over kilder på /om/",
}


def raakoder(tekst: str) -> set[str]:
    """Ordene i teksten som har formen til en råkode, uten unntakene."""
    tekst = TILLATELSE.sub(" ", tekst)
    funn = {m.group(0) for form in FORMER.values() for m in form.finditer(tekst)}
    return funn


def test_formene_kjenner_igjen_kodene_fra_03_12():
    """Feilen, laget med vilje: radene slik de sto."""
    tekst = ("N-ME-0901 Formål KOMM-MATF 1 022 tonn Status AKTIV "
             "Eiertype: LimitedLiabilityCompany → PublicLimitedCompany "
             "Arter OTHER_FISH Nova Sea AS, Lurøy")
    assert raakoder(tekst) == {"KOMM-MATF", "AKTIV", "LimitedLiabilityCompany",
                               "PublicLimitedCompany", "OTHER_FISH"}
    assert not raakoder("kommersiell, matfisk · aktiv · aksjeselskap · "
                        "Tillatelse T-D-0009 · Mowi ASA")


@trenger_bygg
def test_ingen_raakode_i_synlig_tekst():
    funn: dict[str, list[str]] = {}
    sett = set()
    for rel in sider_i_bygget():
        koder = raakoder(synlig_i_bygget(rel))
        sett |= koder
        for kode in sorted(koder - set(UNNTAK)):
            funn.setdefault(kode, []).append(rel)
    assert not funn, {k: (len(v), v[:3]) for k, v in sorted(funn.items())}
    ubrukt = sorted(set(UNNTAK) - sett)
    assert not ubrukt, f"unntak som ikke lenger treffer noe: {ubrukt}"


@trenger_bygg
def test_ingen_kode_fra_tabellene_i_synlig_tekst():
    """Kodene vi har ord for, ved navn. Fanger også en kode formene over
    ikke kjenner igjen."""
    koder = {k for tabell in TABELLER.values() for k in tabell}
    monster = re.compile(r"(?<![-\w])(?:" + "|".join(
        re.escape(k) for k in sorted(koder, key=len, reverse=True)) + r")(?![-\w])")
    funn = {}
    for rel in sider_i_bygget():
        treff = sorted(set(monster.findall(synlig_i_bygget(rel))))
        if treff:
            funn[rel] = treff
    assert not funn, f"{len(funn)} sider: {dict(list(funn.items())[:5])}"


class _Tillatelsestabell(HTMLParser):
    """Ordene i kolonnen «Formål» og kodene i lista under tabellen."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ord: set[str] = set()
        self.koder: set[str] = set()
        self._i = ""
        self._tekst: list[str] = []

    def handle_starttag(self, tagg, attrs):
        a = dict(attrs)
        if a.get("data-felt") == "tillatelse_type" and tagg in ("td", "code"):
            self._i, self._tekst = tagg, []

    def handle_endtag(self, tagg):
        if self._i and tagg == self._i:
            tekst = " ".join("".join(self._tekst).split())
            (self.ord if tagg == "td" else self.koder).add(tekst)
            self._i = ""

    def handle_data(self, data):
        if self._i:
            self._tekst.append(data)


@trenger_bygg
def test_koden_staar_bak_et_klikk_paa_samme_side():
    """Ingenting er slettet: hvert ord i kolonnen «Formål» har registerets
    etikett i lista under tabellen, og lista er lukket."""
    ord_til_kode = {o: k for k, o in visningsord.TILLATELSESTYPE.items()}
    sider = [r for r in sider_i_bygget()
             if r.startswith(("lokalitet/", "selskap/"))]
    med_tabell = 0
    for rel in sider:
        side = (NETTSTED / rel).read_text(encoding="utf-8")
        if 'data-felt="tillatelse_type"' not in side:
            continue
        med_tabell += 1
        p = _Tillatelsestabell()
        p.feed(side)
        ventet = {ord_til_kode[o] for o in p.ord if o in ord_til_kode}
        assert p.koder == ventet, (rel, sorted(p.koder ^ ventet))
        assert not p.ord & set(visningsord.TILLATELSESTYPE), rel
        # LUKKET: ingen `open`. Lokalitetssiden har kilde og dato på
        # elementet (`merke(h)`), selskapssiden har det ikke.
        apning = re.search(r'<details class="tallboks kodeliste"([^>]*)>', side)
        assert apning and "open" not in apning.group(1).split(), rel
    assert med_tabell > 1000, med_tabell


@trenger_bygg
def test_ukefila_har_kildens_kode():
    """Fryst ved uke 49: ti tillatelser gikk fra et aksjeselskap til et
    allmennaksjeselskap. Siden viser ordene, fila registerets kode."""
    uke = NETTSTED / "endringer" / "2026-49"
    if not uke.is_dir():
        pytest.skip("bygget har ikke uke 49")
    rader = [r for r in csv.DictReader(io.StringIO(
        "\n".join(l for l in (uke / "endringer.csv").read_text(encoding="utf-8")
                  .splitlines() if not l.startswith("#"))))
             if r["felt"] == "eier_type"]
    assert len(rader) == 10
    assert {(r["fra"], r["til"]) for r in rader} == {
        ("LimitedLiabilityCompany", "PublicLimitedCompany")}
    data = json.loads((uke / "endringer.json").read_text(encoding="utf-8"))
    assert {(h["fra"], h["til"]) for h in data["hendelser"]
            if h["felt"] == "eier_type"} == {
        ("LimitedLiabilityCompany", "PublicLimitedCompany")}
    side = synlig_i_bygget("endringer/2026-49/index.html")
    assert "LimitedLiabilityCompany" not in side
