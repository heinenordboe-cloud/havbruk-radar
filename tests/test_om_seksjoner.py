"""/om/ starter med hva og hvem, og resten står bak et klikk (R1c punkt 9).

«Hva dette er» og «Hvem som står bak» er åpen tekst. Hver av de andre
seksjonene er en <details> med SAMME id som overskriften hadde, så hver
lenke til /om/#… lander som før. De sendes åpne (`open data-lukk-ved-js`):
uten skript står alt åpent, med skript lukker `kystloggen.js` dem og åpner
den adressen peker på.

MÅLT 07.12.2026 i Chromium, Firefox og WebKit (Playwright 1.63), med og
uten skript, på bygget av 39a2f08 og på et bygg med endringen:

  FØR    /om/ var 7 988–8 252 px høy. Med skript landet alle 23 ankrene
         på åpen tekst. Uten skript landet de ni `lesing-*`-ankrene på en
         LUKKET <details> i alle tre nettleserne: ingen av dem åpner selv
         en <details> som ER målet for lenken. Et mål INNE i en lukket
         <details> åpnet alle tre selv.
  ETTER  med skript 18 lukkede <details> og 2 303 px, uten skript 18 åpne.
         Alle 23 ankrene lander på åpen tekst i alle tre, med og uten
         skript.

De siste prøvene trenger et bygget nettsted (`HAVBRUK_NETTSTED`) og
kjøres i porten. Nettleserprøven hopper over en nettleser som ikke er
installert for Playwright (`playwright install firefox webkit`).
"""
import os
import re
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

import publiseringsvakt
from tests.test_nettsted import _om
from tests.test_raakoder import synlig_utenfor_details

MALER = Path(__file__).resolve().parents[1] / "maler"
NETTSTED = Path(os.environ.get("HAVBRUK_NETTSTED", "") or "/finnes-ikke")
trenger_bygg = pytest.mark.skipif(
    not (NETTSTED / "om" / "index.html").is_file(),
    reason="HAVBRUK_NETTSTED peker ikke på et bygget nettsted")

# Heines tre avsnitt, ordrett (R1c, 03.12.2026).
HVA = [
    "Fiskeridirektoratet, Brønnøysundregistrene, BarentsWatch og Lovdata viser "
    "hvordan ting er i dag. Når noe endres, skrives det gamle over.",
    "Kystloggen henter registrene hver uke og tar vare på hver versjon. Da kan du "
    "se hva som har endret seg, og når: eierskifter, kapasitet, fisk i sjøen og "
    "lusetall, per anlegg, selskap og kommune.",
    "Tallene står slik etatene oppgir dem. Sammenstillingen er vår, og ingen av "
    "etatene står bak den.",
]
HVEM = ("Kystloggen er laget og drives av Heine Valø Nordbøe fra Trondheim. "
        "Han studerer økonomi i USA og har jobbet på produksjonsgulvet i en "
        "fiskefabrikk, med slakting og skjæring. Kontakt: kontakt@kystloggen.no")

# Seksjonene som er en <details>, i rekkefølgen på siden, og forklaringene
# under «Slik leser du tallene». Id-ene er adresser andre sider lenker til.
SEKSJONER = ["innsamling", "lesing", "trafikklys", "dekning", "gjenbruk", "kilder",
             "hva-vi-ikke-gjor", "sitering", "hva-nettstedet-laaner"]
FORKLARINGER = ["lesing-lus", "lesing-alder", "lesing-endringer", "lesing-fisk",
                "lesing-biomasse", "lesing-tillatelser", "lesing-selskap",
                "lesing-register", "lesing-bevis"]


def _artikkel(html: str) -> str:
    flat = " ".join(html.split())
    return flat[flat.index('<article class="om-tekst">'):flat.index("</article>")]


def _seksjon(artikkel: str, ident: str) -> str:
    """Hele <details> med id-en, også de som ligger inni den."""
    start = artikkel.rindex("<details", 0, artikkel.index(f'id="{ident}"'))
    dybde = 0
    for m in re.finditer(r"<details\b|</details>", artikkel[start:]):
        dybde += 1 if m.group(0) != "</details>" else -1
        if dybde == 0:
            return artikkel[start:start + m.end()]
    raise AssertionError(f"<details id={ident}> lukkes ikke")


def _tekst(html: str) -> str:
    return " ".join(re.sub(r"<[^>]+>", " ", html).split())


# ----------------------------------------------------------- malen


def test_om_starter_med_heines_tre_avsnitt():
    """Ordrett, og hvert <p> innenfor avsnittsgrensa. Første avsnitt er
    136 tegn og andre 193: setningene står i hver sin <p>, og den lange
    setningen er delt ved kolonet. Ordene er de samme."""
    art = _artikkel(_om())
    start = art[art.index('<h2 id="hva">'):art.index('<h2 id="hvem">')]
    grupper = re.findall(r'<div class="om-avsnitt">(.*?)</div>', start)
    biter = [[re.sub(r"<[^>]+>", "", p).strip() for p in re.findall(r"<p>(.*?)</p>", g)]
             for g in grupper]
    assert [" ".join(b) for b in biter] == HVA
    assert [len(b) for b in biter] == [2, 3, 1]
    assert max(len(p) for b in biter for p in b) <= publiseringsvakt.AVSNITTSGRENSE
    assert [len(a) for a in HVA] == [136, 193, 96]
    # Ingenting annet står mellom overskriften og «Hvem som står bak».
    rest = re.sub(r'<div class="om-avsnitt">.*?</div>', "", start)
    assert rest.replace('<h2 id="hva">Hva dette er</h2>', "").strip() == ""


def test_hvem_som_staar_bak_har_kontakten_og_ikke_linja_om_koden():
    """Heines tekst, med adressen fra konfigurasjonen og uten punktum
    etter den. Linja om kildekoden står under innsamlingen."""
    art = _artikkel(_om(kontakt="kontakt@kystloggen.no"))
    hvem = art[art.index('<h2 id="hvem">'):art.index("<details")]
    assert _tekst(hvem) == "Hvem som står bak " + HVEM
    assert ('Kontakt: <a href="mailto:kontakt@kystloggen.no">kontakt@kystloggen.no</a>'
            "</p>") in hvem
    assert "Kildekoden" not in hvem
    assert ("<p>Koden, beslutningsloggen og målingene ligger åpent: se «Kildekoden» "
            "nederst på siden.</p>") in _seksjon(art, "innsamling")


def test_hver_annen_seksjon_er_en_details_med_samme_id():
    art = _artikkel(_om())
    aapninger = re.findall(
        r'<details class="tallboks om-seksjon" id="([^"]+)" open data-lukk-ved-js> '
        r"<summary><h2>([^<]+)</h2></summary>", art)
    assert [i for i, _ in aapninger] == SEKSJONER
    assert dict(aapninger)["innsamling"] == "Hvordan det samles inn, og hvor ofte"
    # Id-en står på <details> og ikke på overskriften: det er <details>
    # skriptet åpner når adressen peker dit.
    assert re.findall(r'<h2 id="([^"]+)">', art) == ["hva", "hvem"]
    assert art.count("<h2") == 2 + len(SEKSJONER)
    assert re.findall(r'<details class="forklaring" id="([^"]+)" open data-lukk-ved-js>',
                      art) == FORKLARINGER
    # HVER <details> på siden sendes åpen og lukkes av skriptet.
    alle = re.findall(r"<details\b[^>]*>", art)
    assert len(alle) == 18 and all(a.endswith(" open data-lukk-ved-js>") for a in alle)
    assert art.count("<details") == art.count("</details>")
    # Forklaringene ligger i «Slik leser du tallene», og seksjonene ligger
    # ved siden av hverandre, ikke i hverandre.
    lesing = _seksjon(art, "lesing")
    assert all(f'id="{f}"' in lesing for f in FORKLARINGER)
    for ident in SEKSJONER:
        inni = _seksjon(art, ident)
        assert [i for i in SEKSJONER if f'id="{i}"' in inni] == [ident], ident


def test_ankrene_fra_foer_finnes_fortsatt_ett_sted_hver():
    """Id-ene er adresser. MÅLT 07.12.2026 på bygget av 39a2f08: 15 av dem
    er mål for lenker fra andre sider (4 422 til #lesing, 2 602 til
    #lesing-bevis), og hver finnes fortsatt, én gang."""
    art = _artikkel(_om())
    for ident in ["hva", "hvem", *SEKSJONER, *FORKLARINGER, "lesing-selskap-lokaliteter",
                  "om-ferskhet", "om-lisenser", "om-laan", "kilde-akvakultur"]:
        assert len(re.findall(rf'\bid="{re.escape(ident)}"', art)) == 1, ident


def test_flyttet_ikke_slettet():
    """Linja om Kartverket sto under «Hva dette er» og står under kildene.
    Ingen forklaring er tatt bort for å gjøre siden kortere."""
    art = _artikkel(_om())
    assert "<p>Kystlinja i kartene er Kartverkets.</p>" in _seksjon(art, "kilder")
    for setning in ("Hver henting lagres", "Tom betyr ikke null.",
                    "Summen er sha256 av svaret kilden sendte oss den dagen.",
                    "Ingen roller, ingen gateadresser, ingen fødselsnumre",
                    "Oppgi byggedatoen"):
        assert setning in art, setning


def test_bak_klikket_er_ikke_synlig_tekst_for_porten():
    """Porten og ordprøvene leser en <details> med `data-lukk-ved-js` som
    lukket: overskriften er synlig, teksten bak er ett klikk unna."""
    synlig = synlig_utenfor_details(_om(kontakt="kontakt@kystloggen.no"))
    assert "Hva dette er" in synlig and HVA[2] in synlig
    assert "Kystloggen er laget og drives av" in synlig
    for tittel in ("Hvordan det samles inn, og hvor ofte", "Slik leser du tallene",
                   "Trafikklyset", "Sitering", "Hva nettstedet selv låner"):
        assert tittel in synlig, tittel
    for bak in ("Summen er sha256", "OpenTimestamps", "Én kjøring i uka",
                "Fargen sto i overskriften", "Lakselus"):
        assert bak not in synlig, bak


def test_innholdslista_peker_paa_seksjonene_og_staar_bare_paa_bred_skjerm():
    flat = " ".join(_om().split())
    nav = re.search(r'<nav class="om-innhold".*?</nav>', flat).group(0)
    assert re.findall(r'href="#([^"]+)"', nav) == [
        "hva", "hvem", "innsamling", "lesing", "trafikklys", "dekning", "gjenbruk",
        "kilder", "hva-vi-ikke-gjor", "sitering", "hva-nettstedet-laaner"]
    # På smal skjerm starter siden med «Hva dette er»: lista sto over
    # teksten, ti linjer høy. De lukkede seksjonene er lista der.
    css = (MALER / "stil.css").read_text(encoding="utf-8")
    grunn = css.index(".om-innhold { display: none; }")
    bred = css.index("@media (min-width: 62rem) {\n  .om-to")
    assert grunn < bred
    assert re.search(r"\.om-innhold \{\s*display: block;", css[bred:bred + 400])


def test_skriptet_lukker_foer_det_aapner_for_adressen():
    """Rekkefølgen er hele poenget: først lukkes alt som er sendt åpent,
    så åpnes målet og hver <details> rundt det."""
    js = (MALER / "kystloggen.js").read_text(encoding="utf-8")
    kjede = re.search(r"\[([\w, ]+)\]\.forEach\(function \(del\)", js).group(1)
    kjede = kjede.replace(" ", "").split(",")
    assert kjede.index("lukkAapneDeler") < kjede.index("aapneAnker")
    assert 'document.querySelectorAll("details[data-lukk-ved-js]")' in js
    assert 'if (e.tagName === "DETAILS") e.open = true;' in js
    assert 'window.addEventListener("hashchange", aapne);' in js


# ------------------------------------------------- mot portens bygg

OPPSLAG = """(id) => {
  const maal = document.getElementById(id);
  if (!maal) return {finnes: false};
  const kjede = [];
  for (let e = maal; e; e = e.parentElement)
    if (e.tagName === "DETAILS") kjede.push(e.open);
  let tekst = maal.matches("p, tr") ? maal : maal.querySelector("p, td");
  if (!tekst) { let n = maal.nextElementSibling;
    while (n && !n.matches("p, div, details, table")) n = n.nextElementSibling;
    tekst = n && (n.matches("p") ? n : n.querySelector("p")) || maal; }
  const r = tekst.getBoundingClientRect(), m = maal.getBoundingClientRect();
  return {finnes: true, aapen: kjede.every(Boolean),
          tegnet: (tekst.checkVisibility ? tekst.checkVisibility() : true) && r.height > 0,
          i_vinduet: m.top >= -8 && m.top < window.innerHeight};
}"""

TELLING = """() => [document.querySelectorAll("details[data-lukk-ved-js][open]").length,
                 document.querySelectorAll("details[data-lukk-ved-js]:not([open])").length]"""


def _ider_paa_om() -> set[str]:
    return set(re.findall(r'\bid="([^"]+)"',
                          (NETTSTED / "om" / "index.html").read_text(encoding="utf-8")))


def _lenket_til() -> dict[str, int]:
    """Ankrene på /om/ som andre sider i bygget lenker til, med antall."""
    antall: dict[str, int] = {}
    for fil in NETTSTED.rglob("*.html"):
        if "pagefind" in fil.parts:
            continue
        for a in re.findall(r'href="/om/#([^"]+)"', fil.read_text(encoding="utf-8")):
            antall[a] = antall.get(a, 0) + 1
    return antall


@trenger_bygg
def test_hver_lenke_til_om_i_bygget_treffer_en_id():
    lenket, ider = _lenket_til(), _ider_paa_om()
    assert not set(lenket) - ider, sorted(set(lenket) - ider)
    # MÅLT 07.12.2026: 15 ankre. Bunnteksten på hver side lenker til fire.
    for a in ("lesing", "innsamling", "sitering", "dekning"):
        assert lenket.get(a, 0) > 100, (a, lenket.get(a))
    # Lokalitetssidene lenker til forklaringene.
    assert {"lesing-bevis", "lesing-alder", "lesing-lus"} <= set(lenket)


@pytest.fixture(scope="module")
def tjener():
    """EN TRÅD PER FORBINDELSE. WebKit åpner forbindelser den ikke bruker
    med en gang, og en tjener med én tråd venter da på dem: MÅLT
    07.12.2026 tok WebKit 61 s per kjøring mot en entrådet tjener og 3 s
    mot denne."""
    class Tyst(SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    t = ThreadingHTTPServer(("127.0.0.1", 0), partial(Tyst, directory=str(NETTSTED)))
    threading.Thread(target=t.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{t.server_address[1]}"
    t.shutdown()


@trenger_bygg
@pytest.mark.parametrize("skript", [True, False], ids=["med-skript", "uten-skript"])
@pytest.mark.parametrize("navn", ["chromium", "firefox", "webkit"])
def test_hver_lenke_til_om_lander_paa_aapen_tekst(tjener, navn, skript):
    """Hvert anker andre sider lenker til, hver seksjon og hver forklaring:
    åpnet direkte står hver <details> rundt målet åpen, første avsnitt er
    tegnet og målet står i vinduet. Uten anker er alt lukket med skript og
    åpent uten. Og et ekte klikk på lenkene i bunnteksten lander likt."""
    playwright = pytest.importorskip(
        "playwright.sync_api",
        reason="playwright og nettleserne installeres for hånd "
               "(requirements-verktoy.md), ikke fra requirements-dev.txt")
    ankre = sorted((set(_lenket_til()) | {"hva", "hvem", *SEKSJONER, *FORKLARINGER,
                                          "lesing-lus-dode", "lesing-selskap-lokaliteter",
                                          "kilde-lusetall"}) & _ider_paa_om())
    assert len(ankre) >= 20, ankre
    with playwright.sync_playwright() as p:
        try:
            nettleser = getattr(p, navn).launch()
        except playwright.Error as feil:
            pytest.skip(f"{navn} er ikke installert for Playwright: {str(feil)[:60]}")
        side = nettleser.new_context(java_script_enabled=skript,
                                     viewport={"width": 1280, "height": 800}).new_page()
        side.goto(f"{tjener}/om/", wait_until="load")
        side.wait_for_timeout(200)
        aapne, lukkede = side.evaluate(TELLING)
        assert (aapne, lukkede) == ((0, 18) if skript else (18, 0)), (aapne, lukkede)
        feil = []
        for a in ankre:
            # Fra en tom side, så hvert anker er en ny lasting og ikke et
            # bytte av adresse i samme dokument.
            side.goto("about:blank")
            side.goto(f"{tjener}/om/#{a}", wait_until="load")
            side.wait_for_timeout(50)
            r = side.evaluate(OPPSLAG, a)
            if not (r["finnes"] and r["aapen"] and r["tegnet"] and r["i_vinduet"]):
                feil.append((a, r))
        # Et ekte klikk fra forsiden, på lenkene som står i bunnteksten
        # på hver side.
        for a in ("lesing", "innsamling", "sitering", "dekning"):
            side.goto(f"{tjener}/", wait_until="load")
            side.locator(f'footer a[href="/om/#{a}"]').first.click()
            side.wait_for_url(f"**/om/#{a}")
            side.wait_for_load_state("load")
            side.wait_for_timeout(50)
            r = side.evaluate(OPPSLAG, a)
            if not (r["finnes"] and r["aapen"] and r["tegnet"] and r["i_vinduet"]):
                feil.append(("klikk " + a, r))
        nettleser.close()
    assert not feil, f"{navn}, skript={skript}: {feil[:5]}"


@trenger_bygg
def test_innholdslista_aapner_seksjonen_den_peker_paa(tjener):
    """Samme dokument, bare adressen endres: skriptet åpner seksjonen på
    `hashchange`. Chromium, som resten av nettstedsprøvene."""
    playwright = pytest.importorskip(
        "playwright.sync_api",
        reason="playwright og nettleserne installeres for hånd "
               "(requirements-verktoy.md), ikke fra requirements-dev.txt")
    with playwright.sync_playwright() as p:
        nettleser = p.chromium.launch()
        side = nettleser.new_page(viewport={"width": 1280, "height": 800})
        side.goto(f"{tjener}/om/", wait_until="load")
        for a in ("innsamling", "lesing", "trafikklys", "hva-nettstedet-laaner"):
            side.locator(f'nav.om-innhold a[href="#{a}"]').click()
            side.wait_for_timeout(200)
            r = side.evaluate(OPPSLAG, a)
            assert r["aapen"] and r["tegnet"] and r["i_vinduet"], (a, r)
        # På 390 står lista ikke, og siden starter med «Hva dette er».
        side.set_viewport_size({"width": 390, "height": 844})
        assert not side.locator("nav.om-innhold").is_visible()
        topp = side.evaluate("document.getElementById('hva').getBoundingClientRect().top"
                             " + window.scrollY")
        siste_i_hodet = side.evaluate(
            "document.querySelector('.om-losen').getBoundingClientRect().bottom + window.scrollY")
        assert 0 < topp - siste_i_hodet < 200, (topp, siste_i_hodet)
        nettleser.close()
