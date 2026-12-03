"""Nedlastingene (R1c, 03.12.2026): ingen lenke sender leseren til en fil
nettleseren ikke viser.

MÅLT 03.12.2026 på kystloggen.no. «Anslaget», «Stempelet» og «Ukefila»
under /fasiten/ hadde `download`; .md svarte text/markdown og .ots
application/octet-stream, og nettleseren lastet ned filer en vanlig PC
ikke har program for. «Følg lokaliteten (feed)» øverst på hver side åpnet
rå XML. I bygget av f967ef5 var det 36 slike nedlastinger på fire sider og
2 459 feed-lenker utenfor «Følg med».

REGELEN: en lenke til .md, .yml, .ots eller feed.xml står bak en
<details>, og bare der har den `download`. To unntak:

  «Les …»    knappen som åpner en forseglet fil som tekst. Den har ikke
             `download`, og fila har text/plain i `_headers`.
  Følg med   seksjonen på forsiden (`#folg`), der feedadressene står.

Excel, zip, CSV og JSON er ikke med: de er nedlastinger leseren ber om,
og står som før.

Prøven mot bygget trenger `HAVBRUK_NETTSTED` og kjøres i porten.
"""
import os
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

import pytest

import royktest

NETTSTED = Path(os.environ.get("HAVBRUK_NETTSTED", "") or "/finnes-ikke")
trenger_bygg = pytest.mark.skipif(
    not (NETTSTED / "index.html").is_file(),
    reason="HAVBRUK_NETTSTED peker ikke på et bygget nettsted")

# Filene regelen gjelder. `feed.xml` er hele navnet, ikke en endelse:
# sitemap.xml er ikke noe en side lenker til som en feed.
MAAL = re.compile(r"(?:\.md|\.yml|\.ots|(?:^|/)feed\.xml)$")
# En side uten en slik lenke trenger ikke leses som et tre.
KAN_HA = re.compile(r'<a\b[^>]*\bhref="[^"#?]*(?:\.md|\.yml|\.ots|feed\.xml)["#?]')
TEKSTFIL = re.compile(r"\.(?:md|yml)$")
FOLG_MED = "folg"

# UNNTAK, med grunn. (side, href): hvorfor lenka får stå utenfor <details>.
# Et unntak som ikke lenger treffer en lenke, feller prøven: da skal det ut.
UNNTAK = {
    ("om/index.html", "/naturalearth-LICENSE.md"):
        "lisensen for kartgrunnlaget, i tabellen over det nettstedet låner. "
        "Lenketeksten er lisensens navn («public domain»), ikke «Les …». "
        "Fila er tekst, har text/plain i `_headers` og åpnes i nettleseren.",
}

_TOMME = frozenset({"area", "base", "br", "col", "embed", "hr", "img",
                    "input", "link", "meta", "param", "source", "track", "wbr"})


class _Lenker(HTMLParser):
    """Hver <a> til en fil regelen gjelder, med det som avgjør om den får
    stå: om den er bak en <details>, om den står i «Følg med», om den har
    `download`, og lenketeksten."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stabel: list[tuple[str, str]] = []      # (tagg, id)
        self.funn: list[dict] = []
        self._aapen: dict | None = None

    def handle_starttag(self, tagg, attrs):
        a = dict(attrs)
        if tagg not in _TOMME:
            self.stabel.append((tagg, a.get("id") or ""))
        if tagg != "a":
            return
        href = (a.get("href") or "").split("#")[0].split("?")[0]
        if MAAL.search(href):
            self._aapen = {
                "href": href,
                "download": "download" in a,
                "details": any(t == "details" for t, _ in self.stabel),
                "folg_med": any(i == FOLG_MED for _, i in self.stabel),
                "tekst": [],
            }

    def handle_endtag(self, tagg):
        if tagg == "a" and self._aapen is not None:
            self._aapen["tekst"] = " ".join("".join(self._aapen["tekst"]).split())
            self.funn.append(self._aapen)
            self._aapen = None
        for i in range(len(self.stabel) - 1, -1, -1):
            if self.stabel[i][0] == tagg:
                del self.stabel[i:]
                break

    def handle_data(self, data):
        if self._aapen is not None:
            self._aapen["tekst"].append(data)


def lenker(side: str) -> list[dict]:
    p = _Lenker()
    p.feed(side)
    return p.funn


def brudd(side: str) -> list[str]:
    """Lenkene på siden som bryter regelen, som «grunn: href «tekst»»."""
    ut = []
    for l in lenker(side):
        merke = f"{l['href']} «{l['tekst']}»"
        if l["details"]:
            continue
        if l["download"]:
            ut.append(f"download utenfor <details>: {merke}")
        elif l["tekst"].startswith("Les ") and TEKSTFIL.search(l["href"]):
            continue
        elif l["folg_med"] and l["href"].endswith("feed.xml"):
            continue
        else:
            ut.append(f"utenfor <details>: {merke}")
    return ut


# ------------------------------------------------ regelen, på laget markup


def test_en_nedlasting_utenfor_details_er_et_brudd():
    """Feilen fra 03.12.2026, laget med vilje: knappene slik de sto."""
    side = ('<ul><li><a class="handling" href="a.md" download>Anslaget</a></li>'
            '<li><a class="handling" href="a.md.ots" download>Stempelet</a></li>'
            '<li><a class="handling" href="/fasiten/2026-48.yml" download>Ukefila</a></li>'
            '<li><a class="handling" href="feed.xml">Følg lokaliteten (feed)</a></li></ul>')
    assert brudd(side) == [
        "download utenfor <details>: a.md «Anslaget»",
        "download utenfor <details>: a.md.ots «Stempelet»",
        "download utenfor <details>: /fasiten/2026-48.yml «Ukefila»",
        "utenfor <details>: feed.xml «Følg lokaliteten (feed)»"]


def test_les_knappen_og_folg_med_er_unntakene():
    side = ('<a class="handling" href="a.md">Les anslaget</a>'
            '<a class="handling" href="/fasiten/2026-48.yml">Les ukefila</a>'
            '<section id="folg"><p><a href="/endringer/feed.xml">Alle endringer</a></p></section>')
    assert brudd(side) == []
    # Et stempel leses ikke: «Les …» gjelder bare tekstfilene.
    assert brudd('<a href="a.md.ots">Les stempelet</a>') == [
        "utenfor <details>: a.md.ots «Les stempelet»"]
    # «Les …» med `download` er en nedlasting.
    assert brudd('<a href="a.md" download>Les anslaget</a>') == [
        "download utenfor <details>: a.md «Les anslaget»"]
    # En .md-lenke som ikke er en «Les …»-knapp, heller ikke i «Følg med».
    assert brudd('<section id="folg"><a href="a.md">Anslaget</a></section>') == [
        "utenfor <details>: a.md «Anslaget»"]


def test_bak_details_kan_download_staa():
    side = ('<details id="sjekk"><summary>Kontroller selv</summary><ol><li>'
            '<a href="a.md" download><code>a.md</code></a> '
            '<a href="a.md.ots" download><code>a.md.ots</code></a></li></ol>'
            '<a href="/endringer/feed.xml">/endringer/feed.xml</a></details>')
    assert brudd(side) == []
    assert [(l["href"], l["download"], l["details"]) for l in lenker(side)] == [
        ("a.md", True, True), ("a.md.ots", True, True),
        ("/endringer/feed.xml", False, True)]
    # Etter at <details> er lukket, gjelder regelen igjen.
    assert brudd(side + '<a href="b.ots" download>Stempelet</a>') == [
        "download utenfor <details>: b.ots «Stempelet»"]


def test_andre_nedlastinger_er_ikke_med():
    side = ('<a href="lus.xlsx" download>Excel (.xlsx)</a>'
            '<a href="lus.zip" download>Data (.zip)</a>'
            '<a href="/kommune/andeler.csv" download>Last ned tabellen (CSV)</a>'
            '<a href="endringer.json">JSON</a><a href="/sitemap.xml">Sidekart</a>')
    assert lenker(side) == [] and brudd(side) == []


# ---------------------------------------------------- mot portens bygg


def _sider():
    for fil in sorted(NETTSTED.rglob("*.html")):
        rel = fil.relative_to(NETTSTED).as_posix()
        if not rel.startswith("pagefind/"):
            yield rel, fil.read_text(encoding="utf-8")


@trenger_bygg
def test_ingen_side_laster_ned_en_fil_leseren_ikke_kan_aapne():
    funn, sett, brukt = [], 0, set()
    for rel, side in _sider():
        sett += 1
        if not KAN_HA.search(side):
            continue
        for b in brudd(side):
            unntak = next((u for u in UNNTAK if u[0] == rel
                           and b.startswith(f"utenfor <details>: {u[1]} «")), None)
            if unntak:
                brukt.add(unntak)
            else:
                funn.append(f"{rel}: {b}")
    assert sett > 100, "fant ikke sidene"
    assert not funn, f"{len(funn)} lenker: {funn[:8]}"
    assert brukt == set(UNNTAK), f"unntak som ikke treffer: {set(UNNTAK) - brukt}"
    # Fila unntaket peker på, er tekst nettleseren viser.
    for _, sti in UNNTAK:
        assert royktest.innholdstype(NETTSTED, sti) == "text/plain; charset=utf-8", sti


@trenger_bygg
def test_les_knappene_aapner_tekst_og_filene_finnes():
    """«Les anslaget», «Les påstandene» og «Les ukefila»: fila ligger i
    bygget, og `_headers` gir den text/plain med tegnsett, så nettleseren
    viser den i stedet for å laste den ned."""
    knapper = []
    for rel, side in _sider():
        if not KAN_HA.search(side):
            continue
        for l in lenker(side):
            if not l["details"] and l["tekst"].startswith("Les "):
                knapper.append((rel, l["tekst"],
                                urljoin("/" + rel, l["href"])))
    assert {t for _, t, _ in knapper} == {"Les anslaget", "Les påstandene", "Les ukefila"}
    for rel, tekst, sti in knapper:
        assert (NETTSTED / sti.lstrip("/")).is_file(), (rel, tekst, sti)
        assert royktest.innholdstype(NETTSTED, sti) == "text/plain; charset=utf-8", (rel, sti)


@trenger_bygg
def test_feedene_finnes_fortsatt_og_staar_i_hodet_paa_siden():
    """Lenka er tatt ut av knapperaden, ikke feeden. En nyhetsleser finner
    den av `<link rel="alternate">` i hodet på siden."""
    for rel in ("lokalitet", "selskap", "produksjonsomrade"):
        mappe = next(p for p in sorted((NETTSTED / rel).iterdir())
                     if (p / "feed.xml").is_file() and (p / "index.html").is_file())
        side = (mappe / "index.html").read_text(encoding="utf-8")
        hode = side.split("</head>")[0]
        assert re.search(r'<link rel="alternate" type="application/atom\+xml" href="[^"]*feed\.xml"',
                         hode), mappe
        assert brudd(side) == [], mappe
    forside = (NETTSTED / "index.html").read_text(encoding="utf-8")
    folg = re.search(r'<section[^>]*id="folg".*?</section>', forside, re.S).group(0)
    assert "<summary>Adressene, for nyhetslesere</summary>" in folg
    assert 'href="/endringer/feed.xml"' in folg
